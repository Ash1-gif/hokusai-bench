"""NPU experiments, round 2 (not part of the Hokusai Bench core; score and report stay unchanged).

Modes:
  energy      Energy per token from the battery counter (energy_now, else charge_now × voltage_now),
              difference before/after. Idle 2 min, then NPU / Vulkan alternating, 3 pairs, each run
              at least 2 min of back-to-back answers. On battery only.
  concurrent  Big model on the iGPU (llama.cpp Vulkan) alone, then while the NPU answers non-stop.
              How much does the iGPU slow down, how fast is the NPU meanwhile? AC power is fine.
  sustain     Several quants of the big model, each under minutes of non-stop load on the iGPU,
              starting from the same cool state. Does a smaller quant win more in steady state
              (power/thermal limit) than in short runs? Optional perplexity per quant.
  parallel    Big model with -np 1/2/4 slots, as many requests at once, non-stop for minutes.
              Total t/s and J/token: weights are read once for several answers.
  ppl         Perplexity of Qwen3-1.7B: OpenVINO INT4 (same IR as on the NPU, evaluated on the CPU)
              vs. GGUF Q4_K_M and Q8_0 (llama-perplexity), same text and method (512-token chunks,
              second half of each chunk scored, like llama-perplexity).

Run with the experiment venv and the newer NPU compiler (see docs/npu-experiment.md):
    LD_LIBRARY_PATH=~/llm-bench/npu/driver-1.32.0/lib \\
    experiments/npu/.venv/bin/python -I experiments/npu/npu_suite.py energy
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # own helpers only (-I drops the script folder from sys.path)
from npu_vs_vulkan import GEN_TOKENS, find_llama_server, free_port, post, prompt_text  # noqa: E402

HOME = Path.home()
OV_MODEL = HOME / "llm-bench/npu/qwen3-1.7b-int4-sym-ov"
SMALL_GGUF = HOME / "llm-bench/models/qwen3-1.7b/Qwen3-1.7B-Q4_K_M.gguf"
SMALL_Q8 = HOME / "llm-bench/models/qwen3-1.7b-q8_0/Qwen3-1.7B-Q8_0.gguf"
BIG_GGUF = HOME / "llm-bench/models/qwen3.6-35b-a3b/Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf"
PPL_TEXT = HERE.parent.parent / "src/atelier/data/quant_text_de.txt"
PPL_CTX, PPL_CHUNKS = 512, 10  # same as atelier.quant


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# -- battery energy counter -------------------------------------------------------------
def battery() -> Path:
    return sorted(Path("/sys/class/power_supply").glob("BAT*"))[0]


def _int(p: Path) -> int | None:
    try:
        return int(p.read_text().strip())
    except (OSError, ValueError):
        return None


def counter(bat: Path) -> tuple[float, str]:
    """Remaining energy in Wh and its source. charge_now (µAh) × voltage_now (µV) = 1e-12 Wh."""
    e = _int(bat / "energy_now")
    if e is not None:
        return e / 1e6, "energy_now"
    return _int(bat / "charge_now") * _int(bat / "voltage_now") / 1e12, "charge_now×voltage_now"


def wait_tick(bat: Path, timeout_s: float = 30) -> None:
    """Start right after the counter changed, so the first step is not half used."""
    first = _int(bat / "energy_now") or _int(bat / "charge_now")
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        now = _int(bat / "energy_now") or _int(bat / "charge_now")
        if now != first:
            return
        time.sleep(0.2)


class Energy:
    def __init__(self, bat: Path):
        self.bat = bat

    def __enter__(self) -> "Energy":
        wait_tick(self.bat)
        self.e0, self.source = counter(self.bat)
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc) -> None:
        wait_tick(self.bat)
        self.seconds = time.perf_counter() - self.t0
        self.e1, _ = counter(self.bat)
        self.wh = self.e0 - self.e1
        self.watts = self.wh * 3600 / self.seconds if self.seconds else None


# -- telemetry: iGPU clock, throttle reasons, CPU load, temperature, RAPL ---------------
GT = Path("/sys/class/drm/card1/device/tile0/gt0/freq0")  # xe driver, render GT of the Arc B390
RAPL = Path("/sys/class/powercap/intel-rapl:0")             # package: CPU + iGPU + NPU
RAPL_MMIO = Path("/sys/class/powercap/intel-rapl-mmio:0")


def pl1_w() -> dict:
    """Current PL1 (long_term) in W from MSR and MMIO; readable without root."""
    out = {}
    for key, base in (("msr", RAPL), ("mmio", RAPL_MMIO)):
        v = _int(base / "constraint_0_power_limit_uw")
        out[key] = v / 1e6 if v is not None else None
    return out


def _find_gt() -> Path | None:
    hits = sorted(Path("/sys/class/drm").glob("card*/device/tile0/gt0/freq0"))
    return hits[0] if hits else None


def _cpu_jiffies() -> tuple[int, int]:
    f = Path("/proc/stat").read_text().split("\n")[0].split()[1:]
    vals = [int(x) for x in f]
    idle = vals[3] + vals[4]
    return sum(vals) - idle, sum(vals)


def _pkg_temp() -> float | None:
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        if (h / "name").read_text().strip() == "coretemp":
            v = _int(h / "temp1_input")
            return v / 1000 if v else None
    return None


def rapl_uj() -> int | None:
    return _int(RAPL / "energy_uj")


class Sampler:
    """Background samples every 0.25 s: iGPU clock and throttle reasons, CPU busy %, own process CPU
    (OpenVINO runs in this process), package temperature. RAPL package energy when readable."""

    def __init__(self, interval_s: float = 0.25):
        self.gt = _find_gt()
        self.interval = interval_s
        self.rows: list[dict] = []
        self._stop = threading.Event()

    def __enter__(self) -> "Sampler":
        import os
        self.rows = []
        self._stop.clear()
        self.t0 = time.perf_counter()
        self.proc0 = sum(os.times()[:2])
        self.rapl0 = rapl_uj()
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()
        return self

    def _run(self) -> None:
        busy0, tot0 = _cpu_jiffies()
        while not self._stop.wait(self.interval):
            busy, tot = _cpu_jiffies()
            row = {"cpu_busy": 100 * (busy - busy0) / max(1, tot - tot0), "temp": _pkg_temp(),
                   **{f"pl1_{k}": v for k, v in pl1_w().items()}}
            row["t"] = time.perf_counter()
            r = rapl_uj()
            if r is not None:
                row["rapl_uj"] = r
            busy0, tot0 = busy, tot
            if self.gt:
                row["act_mhz"] = _int(self.gt / "act_freq")
                row["cur_mhz"] = _int(self.gt / "cur_freq")
                th = self.gt / "throttle"
                row["throttle"] = [r.name[7:] for r in sorted(th.glob("reason_*")) if _int(r) == 1]
            self.rows.append(row)

    def __exit__(self, *exc) -> None:
        import os
        self._stop.set()
        self._th.join()
        self.seconds = time.perf_counter() - self.t0
        self.proc_cpu_s = sum(os.times()[:2]) - self.proc0
        r1 = rapl_uj()
        self.rapl_j = None
        if self.rapl0 is not None and r1 is not None:
            wrap = _int(RAPL / "max_energy_range_uj") or 0
            d = r1 - self.rapl0 if r1 >= self.rapl0 else r1 + wrap - self.rapl0
            self.rapl_j = d / 1e6

    def summary(self) -> dict:
        rs = self.rows
        med = lambda k: round(statistics.median(r[k] for r in rs if r.get(k) is not None), 1) \
            if any(r.get(k) is not None for r in rs) else None
        busy = [r["act_mhz"] for r in rs if r.get("act_mhz")]
        reasons: dict[str, float] = {}
        for r in rs:
            for name in r.get("throttle") or []:
                reasons[name] = reasons.get(name, 0) + 1
        pl1 = {k: sorted({r[f"pl1_{k}"] for r in rs if r.get(f"pl1_{k}") is not None}) for k in ("msr", "mmio")}
        out = {"samples": len(rs), "cpu_busy_pct": med("cpu_busy"), "temp_c": med("temp"),
               "temp_max_c": max((r["temp"] for r in rs if r.get("temp")), default=None),
               "pl1_values_w": pl1,
               "igpu_act_mhz_median_active": round(statistics.median(busy)) if busy else None,
               "igpu_active_pct": round(100 * len(busy) / len(rs), 1) if rs else None,
               "igpu_cur_mhz_median": med("cur_mhz"),
               "throttle_pct": {k: round(100 * v / len(rs), 1) for k, v in sorted(reasons.items())},
               "process_cpu_cores": round(self.proc_cpu_s / self.seconds, 2) if self.seconds else None}
        if self.rapl_j is not None:
            out.update(rapl_j=round(self.rapl_j, 1), rapl_w=round(self.rapl_j / self.seconds, 2))
        return out


# -- devices ----------------------------------------------------------------------------
class Vulkan:
    """llama-server on the iGPU, bound to 127.0.0.1 with a random key."""

    def __init__(self, gguf: Path, extra: list[str] | None = None, ctx: int = 4096, slots: int = 1):
        import os
        self.key = os.urandom(12).hex()
        self.port = free_port()
        binary = find_llama_server()
        self.cmd = [binary, "-m", str(gguf), "-ngl", "99", "-fa", "on", "-c", str(ctx), "-np", str(slots),
                    "--no-webui", "--host", "127.0.0.1", "--port", str(self.port), "--api-key", self.key,
                    *(extra or [])]
        self.log = HERE / f"server-{gguf.stem}.log"

    def __enter__(self) -> "Vulkan":
        import urllib.request
        self.proc = subprocess.Popen(self.cmd, stdout=open(self.log, "wb"), stderr=subprocess.STDOUT)
        for _ in range(600):
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server beendet, siehe {self.log}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.5)
        self.answer(16)
        return self

    def __exit__(self, *exc) -> None:
        self.proc.terminate()
        self.proc.wait(timeout=60)

    def answer(self, n: int = GEN_TOKENS) -> dict:
        body = {"prompt": prompt_text(), "n_predict": n, "ignore_eos": True, "cache_prompt": False,
                "temperature": 0.6, "seed": 42}
        t = post(f"http://127.0.0.1:{self.port}/completion", body, self.key).get("timings") or {}
        return {"prompt_tps": t.get("prompt_per_second"), "answer_tps": t.get("predicted_per_second"),
                "tokens": t.get("predicted_n") or 0}


class NPU:
    def __init__(self, model: Path | None = None):
        model = model or OV_MODEL
        import openvino_genai as ov_genai
        self.g = ov_genai
        t0 = time.perf_counter()
        self.pipe = ov_genai.LLMPipeline(str(model), "NPU", CACHE_DIR=str(model / ".ov-cache-npu"),
                                         MAX_PROMPT_LEN=1024, MIN_RESPONSE_LEN=GEN_TOKENS)
        self.load_s = time.perf_counter() - t0
        self.cfg = ov_genai.GenerationConfig()
        self.cfg.max_new_tokens = GEN_TOKENS
        self.cfg.ignore_eos = True
        if hasattr(self.cfg, "apply_chat_template"):
            self.cfg.apply_chat_template = False
        self.answer()  # warm-up

    def answer(self) -> dict:
        res = self.pipe.generate([prompt_text()], self.cfg)
        pm = res.perf_metrics
        ttft = pm.get_ttft().mean / 1000
        n_in = pm.get_num_input_tokens()
        return {"prompt_tps": n_in / ttft if ttft else None, "answer_tps": pm.get_throughput().mean,
                "tokens": pm.get_num_generated_tokens()}


def loop(dev, min_s: float) -> dict:
    """Answers back to back for at least min_s seconds."""
    out, t0 = [], time.perf_counter()
    while time.perf_counter() - t0 < min_s:
        out.append(dev.answer())
    return {"answers": len(out), "tokens": sum(a["tokens"] for a in out),
            "answer_tps": statistics.median(a["answer_tps"] for a in out),
            "prompt_tps": statistics.median(a["prompt_tps"] for a in out if a["prompt_tps"])}


def power_profile() -> str | None:
    try:
        return Path("/sys/firmware/acpi/platform_profile").read_text().strip()
    except OSError:
        return None


# -- modes ------------------------------------------------------------------------------
REVOKE = "RAPL-Freigabe jetzt zurücknehmen: sudo chmod o-r /sys/class/powercap/intel-rapl:0/energy_uj"


def mode_energy(a) -> dict:
    """Wrapper: always print the revoke hint when RAPL was readable, also after errors or Ctrl+C."""
    readable = rapl_uj() is not None
    log(f"RAPL lesbar: {'ja' if readable else 'nein'}")
    try:
        return _mode_energy(a)
    finally:
        if readable:
            print("\n" + REVOKE, flush=True)


def _mode_energy(a) -> dict:
    bat = battery()
    on_battery = (bat / "status").read_text().strip() == "Discharging"
    if not on_battery and rapl_uj() is None:
        raise SystemExit("Am Netzteil braucht die Messung RAPL (energy_uj nicht lesbar), "
                         "sonst Netzteil abziehen für den Akku-Zähler.")
    meter = (lambda: Energy(bat)) if on_battery else None
    log("Modelle laden (beide bleiben geladen, auch während Leerlauf) …")
    npu = NPU(Path(a.ov_model).expanduser() if a.ov_model else None)
    with Vulkan(SMALL_GGUF) as vk:
        time.sleep(10)
        log(f"Leerlauf {a.seconds:.0f} s …")
        idle, idle_tel = measure(meter, lambda: time.sleep(a.seconds))
        idle_w = idle["watts"]
        source = idle["source"]
        log(f"Leerlauf: {idle_w:.2f} W ({source})")
        runs = []
        for pair in range(1, a.pairs + 1):
            for name, dev in (("NPU", npu), ("Vulkan", vk)):
                time.sleep(10)
                log(f"Paar {pair}: {name} …")
                res: dict = {}
                e, tel = measure(meter, lambda: res.update(loop(dev, a.seconds)))
                r = res
                extra_j = e["joule"] - idle_w * e["seconds"]
                runs.append({"pair": pair, "device": name, **r, "seconds": round(e["seconds"], 1),
                             "joule": round(e["joule"], 1), "watts": round(e["watts"], 2),
                             "extra_watts": round(e["watts"] - idle_w, 2),
                             "j_per_token": round(e["joule"] / r["tokens"], 4),
                             "extra_j_per_token": round(extra_j / r["tokens"], 4), "telemetry": tel})
                log(f"  {name}: {r['answer_tps']:.1f} t/s, {e['watts']:.1f} W, "
                    f"{runs[-1]['extra_j_per_token']:.3f} J/Token über Leerlauf, CPU {tel['cpu_busy_pct']} %")
    return {"mode": "energy", "source": source, "on_battery": on_battery, "npu_model": str(a.ov_model or OV_MODEL),
            "idle_w": round(idle_w, 3), "idle_telemetry": idle_tel, "power_profile": power_profile(), "runs": runs}


def measure(meter, work) -> tuple[dict, dict]:
    """Energy of one work block: battery counter (on battery) or RAPL package (on AC), plus telemetry."""
    with Sampler() as sm:
        if meter:
            with meter() as e:
                work()
            joule, seconds, source = e.wh * 3600, e.seconds, e.source
        else:
            work()
    tel = sm.summary()
    if not meter:
        joule, seconds, source = sm.rapl_j, sm.seconds, "RAPL package (CPU+iGPU+NPU)"
    return {"joule": joule, "seconds": seconds, "watts": joule / seconds, "source": source}, tel


def big_flags() -> list[str]:
    """Tuned server flags of the big model from tuning.json, newest entry (without -lm none issues)."""
    try:
        data = json.loads((HOME / ".local/share/atelier/tuning.json").read_text())
    except (OSError, ValueError):
        return []
    hits = [v for k, v in data.items() if f"|{BIG_GGUF.parent.name}|" in k]
    return list(hits[-1].get("server_args", [])) if hits else []


def mode_concurrent(a) -> dict:
    log("NPU laden …")
    npu = NPU(Path(a.ov_model).expanduser() if a.ov_model else None)
    tel: dict = {}
    log("NPU allein …")
    with Sampler() as sm:
        npu_alone = [npu.answer() for _ in range(a.reps)]
    tel["npu_alone"] = sm.summary()
    flags = big_flags()
    log(f"iGPU-Modell laden: {BIG_GGUF.name} {' '.join(flags)} …")
    with Vulkan(BIG_GGUF, flags, ctx=8192) as vk:
        time.sleep(5)
        log("iGPU allein …")
        with Sampler() as sm:
            alone = [vk.answer() for _ in range(a.reps)]
        tel["igpu_alone"] = sm.summary()
        time.sleep(5)
        log("iGPU, während die NPU durchgehend antwortet …")
        stop = threading.Event()
        npu_during: list[dict] = []

        def npu_worker() -> None:
            while not stop.is_set():
                npu_during.append(npu.answer())

        th = threading.Thread(target=npu_worker, daemon=True)
        th.start()
        time.sleep(3)  # NPU is busy before the first iGPU request
        with Sampler() as sm:
            together = [vk.answer() for _ in range(a.reps)]
        tel["together"] = sm.summary()
        stop.set()
        th.join()
    med = lambda rs, k: round(statistics.median(r[k] for r in rs if r.get(k)), 2)
    for k, v in tel.items():
        log(f"  {k}: {v}")
    return {"mode": "concurrent", "telemetry": tel, "npu_model": str(a.ov_model or OV_MODEL),
            "big_model": BIG_GGUF.name, "big_flags": flags, "power_profile": power_profile(),
            "on_ac": (battery() / "status").read_text().strip() != "Discharging",
            "igpu_alone": {"answer_tps": med(alone, "answer_tps"), "prompt_tps": med(alone, "prompt_tps"), "runs": alone},
            "igpu_with_npu": {"answer_tps": med(together, "answer_tps"), "prompt_tps": med(together, "prompt_tps"),
                              "runs": together},
            "npu_alone": {"answer_tps": med(npu_alone, "answer_tps"), "runs": npu_alone},
            "npu_during": {"answer_tps": med(npu_during, "answer_tps"), "answers": len(npu_during), "runs": npu_during}}


def mode_igpu(a) -> dict:
    """Big model alone on the iGPU, with telemetry and RAPL package power. For the PL1 test:
    run once before and once after PL1 was changed; PL1 (MSR, MMIO) is logged every 0.25 s and
    again after a watch period, to see whether firmware or thermald resets it."""
    if rapl_uj() is None:
        log("Hinweis: RAPL nicht lesbar, Chip-Leistung fehlt.")
    before = pl1_w()
    flags = big_flags()
    log(f"PL1 vorher: {before} · iGPU-Modell laden: {BIG_GGUF.name} {' '.join(flags)} …")
    bat = battery()
    cap0 = _int(bat / "capacity")
    with Vulkan(BIG_GGUF, flags, ctx=8192) as vk:
        time.sleep(5)
        log(f"Leerlauf {a.idle:.0f} s (Modell geladen) …")
        with Sampler() as idle_sm:
            time.sleep(a.idle)
        idle = idle_sm.summary()
        answers: list[dict] = []  # every answer of the whole load, with end time

        def timed() -> dict:
            r = vk.answer()
            answers.append({**r, "t_end": time.perf_counter()})
            return r

        with Sampler() as tl:  # whole load incl. preload: time course
            t_load = time.perf_counter()
            if a.preload:  # past the PL1 averaging window (32 s): steady state, not the turbo budget
                log(f"Vorlast {a.preload:.0f} s (zählt nicht) …")
                t0 = time.perf_counter()
                while time.perf_counter() - t0 < a.preload:
                    timed()
            log(f"Last: {a.reps} Antworten …")
            with Sampler() as sm:
                runs = [timed() for _ in range(a.reps)]
            tel = sm.summary()
        timeline = time_course(tl.rows, answers, t_load)
    tokens = sum(r["tokens"] for r in runs)
    energy = {}
    if sm.rapl_j is not None and idle_sm.rapl_j is not None:
        idle_w = idle_sm.rapl_j / idle_sm.seconds
        energy = {"idle_w": round(idle_w, 2), "chip_w": round(sm.rapl_j / sm.seconds, 2),
                  "j_per_token": round(sm.rapl_j / tokens, 4),
                  "extra_j_per_token": round((sm.rapl_j - idle_w * sm.seconds) / tokens, 4),
                  "seconds": round(sm.seconds, 1), "tokens": tokens}
    log(f"Beobachten, ob PL1 stehen bleibt ({a.watch:.0f} s) …")
    watch = []
    t0 = time.time()
    while time.time() - t0 < a.watch:
        watch.append({"s": round(time.time() - t0), **pl1_w()})
        time.sleep(5)
    after = pl1_w()
    med = lambda k: round(statistics.median(r[k] for r in runs if r.get(k)), 2)
    res = {"mode": "igpu", "big_model": BIG_GGUF.name, "big_flags": flags, "power_profile": power_profile(),
           "on_ac": (battery() / "status").read_text().strip() != "Discharging",
           "battery_pct_start": cap0, "battery_pct_end": _int(bat / "capacity"),
           "battery_status": (bat / "status").read_text().strip(),
           "answer_tps": med("answer_tps"), "prompt_tps": med("prompt_tps"), "energy": energy,
           "runs": runs, "telemetry": tel, "idle_telemetry": idle,
           "preload_s": a.preload, "timeline": timeline, "pl1_before": before, "pl1_after": after, "pl1_watch": watch,
           "pl1_changed": [w for w in watch if (w["msr"], w["mmio"]) != (before["msr"], before["mmio"])]}
    log(f"t/s {res['answer_tps']} (Prompt {res['prompt_tps']}) · Energie {energy}")
    log(f"Telemetrie: {tel}")
    for b in timeline["buckets"]:
        log(f"  {b['from_s']:>4}-{b['to_s']:<4}s: {b['answer_tps']} t/s · {b['act_mhz']} MHz · "
            f"MMIO-PL1 {b['pl1_mmio']} W · Chip {b['chip_w']} W · {b['temp']} °C")
    log(f"Erste 30 s: {timeline['first30_tps']} t/s · danach: {timeline['rest_tps']} t/s · "
        f"MMIO-PL1 zuerst gesenkt nach {timeline['mmio_drop_s']} s")
    log(f"Akku: {cap0} % → {res['battery_pct_end']} % ({res['battery_status']})")
    log(f"PL1 nachher: {after}" + (" (geändert während der Beobachtung!)" if res["pl1_changed"] else " (unverändert)"))
    return res


def time_course(rows: list[dict], answers: list[dict], t0: float, step: float = 15) -> dict:
    """Per 15 s from the start of the load: answer t/s (answers ending there), iGPU clock, MMIO-PL1,
    chip power (RAPL difference) and temperature. Plus first 30 s against the rest."""
    def med(vals):
        vals = [v for v in vals if v is not None]
        return round(statistics.median(vals), 1) if vals else None
    end = max([r["t"] for r in rows] + [a["t_end"] for a in answers] + [t0])
    buckets = []
    lo = 0.0
    while t0 + lo < end:
        hi = lo + step
        rs = [r for r in rows if lo <= r["t"] - t0 < hi]
        an = [a for a in answers if lo <= a["t_end"] - t0 < hi]
        chip = None
        rp = [r for r in rs if r.get("rapl_uj") is not None]
        if len(rp) >= 2 and rp[-1]["rapl_uj"] >= rp[0]["rapl_uj"]:
            chip = round((rp[-1]["rapl_uj"] - rp[0]["rapl_uj"]) / 1e6 / (rp[-1]["t"] - rp[0]["t"]), 1)
        buckets.append({"from_s": int(lo), "to_s": int(hi), "answer_tps": med(a["answer_tps"] for a in an),
                        "act_mhz": med(r.get("act_mhz") or None for r in rs),
                        "pl1_mmio": med(r.get("pl1_mmio") for r in rs), "chip_w": chip,
                        "temp": med(r.get("temp") for r in rs)})
        lo = hi
    drop = next((round(r["t"] - t0) for r in rows if r.get("pl1_mmio") is not None
                 and r["pl1_mmio"] < (rows[0].get("pl1_mmio") or 0)), None)
    first = [a["answer_tps"] for a in answers if a["t_end"] - t0 < 30]
    rest = [a["answer_tps"] for a in answers if a["t_end"] - t0 >= 30]
    return {"buckets": buckets, "first30_tps": med(first), "rest_tps": med(rest), "mmio_drop_s": drop}


# -- sustained load: quants and parallel slots -----------------------------------------
def cool_down(max_temp: float, timeout_s: float) -> dict:
    """Wait until the package is cool and the MMIO-PL1 is back at its usual value, so every
    measurement starts from the same state (the turbo budget is full again)."""
    t0 = time.time()
    mmio_max = max(v for v in (pl1_w()["mmio"], 35.0) if v is not None)
    while time.time() - t0 < timeout_s:
        temp, mmio = _pkg_temp(), pl1_w()["mmio"]
        if temp is not None and temp <= max_temp and (mmio is None or mmio >= mmio_max):
            break
        time.sleep(5)
    return {"waited_s": round(time.time() - t0), "temp": _pkg_temp(), "pl1": pl1_w()}


def sustained(vk: "Vulkan", workers: int, load_s: float, idle_s: float) -> dict:
    """Idle (model loaded), then `workers` clients answer back to back for load_s seconds. New
    answers start only inside the window; the window ends when the last one is done. Every answer
    keeps start/end time, so throughput over time stays traceable to single answers."""
    with Sampler() as idle_sm:
        time.sleep(idle_s)
    answers: list[dict] = []
    lock = threading.Lock()
    t_start = time.perf_counter()

    def client(i: int) -> None:
        while time.perf_counter() - t_start < load_s:
            t0 = time.perf_counter()
            r = vk.answer()
            with lock:
                answers.append({**r, "client": i, "t_start": t0, "t_end": time.perf_counter()})

    with Sampler() as sm:
        ths = [threading.Thread(target=client, args=(i,), daemon=True) for i in range(workers)]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
    wall = time.perf_counter() - t_start
    tokens = sum(a["tokens"] for a in answers)
    tl = time_course(sm.rows, answers, t_start, step=30)
    for b in tl["buckets"]:  # total t/s per 30 s: tokens of answers ending there / covered seconds
        an = [a for a in answers if b["from_s"] <= a["t_end"] - t_start < b["to_s"]]
        span = min(b["to_s"], wall) - b["from_s"]
        b["total_tps"] = round(sum(a["tokens"] for a in an) / span, 1) if an and span > 0 else None
    out = {"workers": workers, "load_s": load_s, "wall_s": round(wall, 1), "answers": len(answers),
           "tokens": tokens, "total_tps": round(tokens / wall, 2),
           "answer_tps_median": round(statistics.median(a["answer_tps"] for a in answers), 2),
           "prompt_tps_median": round(statistics.median(a["prompt_tps"] for a in answers if a["prompt_tps"]), 1),
           "telemetry": sm.summary(), "idle_telemetry": idle_sm.summary(), "timeline": tl,
           "runs": [{k: (round(v - t_start, 2) if k.startswith("t_") else v) for k, v in a.items()}
                    for a in answers]}
    if sm.rapl_j is not None and idle_sm.rapl_j is not None:
        idle_w = idle_sm.rapl_j / idle_sm.seconds
        out["energy"] = {"idle_w": round(idle_w, 2), "chip_w": round(sm.rapl_j / sm.seconds, 2),
                         "j_per_token": round(sm.rapl_j / tokens, 4),
                         "extra_j_per_token": round((sm.rapl_j - idle_w * sm.seconds) / tokens, 4)}
    return out


def print_course(r: dict) -> None:
    for b in r["timeline"]["buckets"]:
        log(f"  {b['from_s']:>4}-{b['to_s']:<4}s: gesamt {b.get('total_tps')} t/s · je Antwort {b['answer_tps']} · "
            f"{b['act_mhz']} MHz · MMIO-PL1 {b['pl1_mmio']} W · Chip {b['chip_w']} W · {b['temp']} °C")


def last_tps(r: dict, seconds: float = 60) -> float | None:
    """Total t/s of the answers that ended in the last `seconds` of the window."""
    end = max(a["t_end"] for a in r["runs"])
    an = [a for a in r["runs"] if a["t_end"] >= end - seconds]
    span = end - min(a["t_start"] for a in an)
    return round(sum(a["tokens"] for a in an) / span, 2) if an and span else None


def mode_sustain(a) -> dict:
    ggufs = [Path(g).expanduser() for g in a.ggufs]
    for g in ggufs:
        if not g.is_file():
            raise SystemExit(f"Fehlt: {g}")
    flags = big_flags()  # same flags for every quant, from the tuning of the big model
    log(f"RAPL lesbar: {'ja' if rapl_uj() is not None else 'nein'} · Flags {' '.join(flags)}")
    runs = []
    try:
        for rnd in range(1, a.rounds + 1):
            for g in (ggufs if rnd % 2 else ggufs[::-1]):  # alternate the order between rounds
                cool = cool_down(a.cool_temp, a.cool_max)
                log(f"Runde {rnd}: {g.name} · abgekühlt nach {cool['waited_s']} s auf {cool['temp']} °C, PL1 {cool['pl1']}")
                with Vulkan(g, flags, ctx=8192) as vk:
                    time.sleep(5)
                    r = sustained(vk, 1, a.load, a.idle)
                r.update(round=rnd, gguf=g.name, size_gb=round(g.stat().st_size / 1e9, 2), cool=cool,
                         first30_tps=r["timeline"]["first30_tps"], rest_tps=r["timeline"]["rest_tps"],
                         last60_tps=last_tps(r))
                log(f"  {g.name}: gesamt {r['total_tps']} t/s · erste 30 s {r['first30_tps']} · "
                    f"letzte 60 s {r['last60_tps']} · Energie {r.get('energy')}")
                print_course(r)
                runs.append(r)
                partial = HERE / f"result-sustain{'-' + a.label if a.label else ''}-partial.json"
                partial.write_text(json.dumps({"mode": "sustain", "flags": flags, "runs": runs}, indent=1))
    finally:
        if rapl_uj() is not None:
            print("\n" + REVOKE, flush=True)
    ppl = {}
    if a.ppl:
        for g in ggufs:
            log(f"Perplexität {g.name} …")
            ppl[g.name] = round(ppl_llama(g), 4)
            log(f"  PPL {ppl[g.name]}")
    return {"mode": "sustain", "flags": flags, "power_profile": power_profile(),
            "on_ac": (battery() / "status").read_text().strip() != "Discharging",
            "ppl_text": PPL_TEXT.name, "ppl": ppl, "runs": runs}


def mode_parallel(a) -> dict:
    flags = big_flags()
    log(f"RAPL lesbar: {'ja' if rapl_uj() is not None else 'nein'} · {BIG_GGUF.name} {' '.join(flags)}")
    runs = []
    try:
        for rnd in range(1, a.rounds + 1):
            for n in (a.slots if rnd % 2 else a.slots[::-1]):
                cool = cool_down(a.cool_temp, a.cool_max)
                log(f"Runde {rnd}: -np {n} · abgekühlt nach {cool['waited_s']} s auf {cool['temp']} °C")
                with Vulkan(BIG_GGUF, flags, ctx=4096 * n, slots=n) as vk:
                    time.sleep(5)
                    r = sustained(vk, n, a.load, a.idle)
                r.update(round=rnd, slots=n, cool=cool, last60_tps=last_tps(r))
                log(f"  -np {n}: gesamt {r['total_tps']} t/s · letzte 60 s {r['last60_tps']} · "
                    f"je Antwort {r['answer_tps_median']} t/s · Energie {r.get('energy')}")
                print_course(r)
                runs.append(r)
    finally:
        if rapl_uj() is not None:
            print("\n" + REVOKE, flush=True)
    return {"mode": "parallel", "big_model": BIG_GGUF.name, "flags": flags, "power_profile": power_profile(),
            "on_ac": (battery() / "status").read_text().strip() != "Discharging", "runs": runs}


def ppl_llama(gguf: Path) -> float:
    binary = str(Path(find_llama_server()).with_name("llama-perplexity"))
    p = subprocess.run([binary, "-m", str(gguf), "-f", str(PPL_TEXT), "-c", str(PPL_CTX), "--chunks", str(PPL_CHUNKS),
                        "-ngl", "99", "-fa", "on"], capture_output=True, text=True, timeout=1800)
    m = re.search(r"Final estimate: PPL = ([0-9.]+)", p.stdout + p.stderr)
    if not m:
        raise RuntimeError((p.stdout + p.stderr)[-500:])
    return float(m.group(1))


def ppl_openvino(model: Path) -> float:
    """Same method as llama-perplexity: chunks of PPL_CTX tokens, score the second half."""
    import torch
    from optimum.intel import OVModelForCausalLM
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model)
    ov = OVModelForCausalLM.from_pretrained(model, device="CPU", compile=True)
    ids = tok(PPL_TEXT.read_text(encoding="utf-8"), return_tensors="pt")["input_ids"][0]
    nll, count = 0.0, 0
    for c in range(PPL_CHUNKS):
        chunk = ids[c * PPL_CTX:(c + 1) * PPL_CTX]
        if len(chunk) < PPL_CTX:
            break
        # A call without past_key_values starts a fresh sequence (optimum resets the state).
        out = ov(input_ids=chunk[None, :], attention_mask=torch.ones((1, PPL_CTX), dtype=torch.long))
        logp = torch.log_softmax(out.logits[0].to(torch.float64), dim=-1)
        first = PPL_CTX // 2
        targets = chunk[first + 1:]
        nll += float(-logp[first:PPL_CTX - 1].gather(1, targets[:, None]).sum())
        count += len(targets)
    return math.exp(nll / count)


def mode_ppl(a) -> dict:
    out = {"mode": "ppl", "text": PPL_TEXT.name, "ctx": PPL_CTX, "chunks": PPL_CHUNKS}
    log("OpenVINO INT4 (CPU, gleiche IR wie auf der NPU) …")
    out["openvino_int4_sym_cw"] = round(ppl_openvino(OV_MODEL), 4)
    log("llama.cpp Q4_K_M …")
    out["gguf_q4_k_m"] = round(ppl_llama(SMALL_GGUF), 4)
    log("llama.cpp Q8_0 (Bezug) …")
    out["gguf_q8_0"] = round(ppl_llama(SMALL_Q8), 4)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["energy", "concurrent", "ppl", "igpu", "sustain", "parallel"])
    ap.add_argument("ggufs", nargs="*", help="sustain: GGUF-Dateien der Quants")
    ap.add_argument("--load", type=float, default=240, help="sustain/parallel: Dauerlast in Sekunden")
    ap.add_argument("--rounds", type=int, default=1, help="sustain/parallel: Runden (Reihenfolge wechselt)")
    ap.add_argument("--slots", type=int, nargs="+", default=[1, 2, 4], help="parallel: Werte für -np")
    ap.add_argument("--cool-temp", type=float, default=60, help="sustain/parallel: Start erst unter dieser Temperatur")
    ap.add_argument("--cool-max", type=float, default=600, help="sustain/parallel: höchstens so lange abkühlen (s)")
    ap.add_argument("--ppl", action="store_true", help="sustain: Perplexität je Quant messen")
    ap.add_argument("--preload", type=float, default=90, help="igpu: Last vor der Messung in Sekunden (PL1-Fenster)")
    ap.add_argument("--idle", type=float, default=60, help="igpu/sustain/parallel: Leerlauf-Messung in Sekunden")
    ap.add_argument("--watch", type=float, default=300, help="igpu: Sekunden, PL1 nach der Messung zu beobachten")
    ap.add_argument("--label", default="", help="Zusatz im Dateinamen der Rohdaten, z. B. pl1-25w")
    ap.add_argument("--seconds", type=float, default=120, help="energy: Mindestdauer pro Messung")
    ap.add_argument("--pairs", type=int, default=3)
    ap.add_argument("--reps", type=int, default=5, help="concurrent: Antworten pro Messpunkt")
    ap.add_argument("--ov-model", help="OpenVINO-Modell für die NPU (Standard: INT4 pro Kanal)")
    ap.add_argument("--big", help="concurrent: GGUF für die iGPU (Standard: Qwen3.6-35B-A3B UD-Q4_K_XL)")
    a = ap.parse_args()
    if a.big:
        global BIG_GGUF
        BIG_GGUF = Path(a.big).expanduser()
    res = {"energy": mode_energy, "concurrent": mode_concurrent, "ppl": mode_ppl, "igpu": mode_igpu,
           "sustain": mode_sustain, "parallel": mode_parallel}[a.mode](a)
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    path = HERE / f"result-{a.mode}{'-' + a.label if a.label else ''}.json"
    path.write_text(json.dumps(res, indent=1))
    log(f"Rohdaten: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
