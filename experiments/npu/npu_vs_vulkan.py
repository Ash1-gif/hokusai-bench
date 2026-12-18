"""NPU experiment: small model on the Intel NPU (OpenVINO GenAI) vs. the iGPU (llama.cpp Vulkan).

Not part of the Hokusai Bench core and not used by score or report. Standard library only;
openvino_genai is imported only for the NPU part and lives in its own venv (see docs/npu-experiment.md).

Measures per device: prompt speed, answer speed (tokens/s) and, on battery, power draw and energy
per answer token. The model is loaded before the measurement starts (NPU compilation can take
minutes); power is sampled only while a request runs. The idle draw is measured first and
subtracted, so "extra W" is what the work costs.

Run on battery, with the laptop otherwise idle:
    experiments/npu/.venv/bin/python -I experiments/npu/npu_vs_vulkan.py \
        --ov-model ~/llm-bench/npu/qwen3-1.7b-int4-sym-ov \
        --gguf ~/llm-bench/models/qwen3-1.7b/Qwen3-1.7B-Q4_K_M.gguf
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

PROMPT_WORDS = 380  # about 500 tokens
GEN_TOKENS = 256


def prompt_text() -> str:
    words = ("Der Maler mischt Farben auf der Palette und zeichnet kleine Figuren mit klaren Umrissen. "
             "Jede Figur bekommt Licht von oben links und einen dunklen Schatten unten rechts. ").split()
    body = " ".join(words[i % len(words)] for i in range(PROMPT_WORDS))
    return body + "\n\nSchreibe eine lange Geschichte über diesen Maler."


# -- power ------------------------------------------------------------------------------
def battery() -> Path | None:
    return next(iter(sorted(Path("/sys/class/power_supply").glob("BAT*"))), None)


def read_int(p: Path) -> int | None:
    try:
        return int(p.read_text().strip())
    except (OSError, ValueError):
        return None


def power_w(bat: Path) -> float | None:
    """Current draw in watts: power_now, else current_now × voltage_now (µA × µV)."""
    p = read_int(bat / "power_now")
    if p is not None:
        return p / 1e6
    i, u = read_int(bat / "current_now"), read_int(bat / "voltage_now")
    return i * u / 1e12 if i is not None and u is not None else None


class PowerMeter:
    def __init__(self, bat: Path | None, interval_s: float = 0.25):
        self.bat, self.interval = bat, interval_s
        self.samples: list[float] = []
        self._stop = threading.Event()
        self._t: threading.Thread | None = None

    def __enter__(self) -> "PowerMeter":
        self.samples, self.t0 = [], time.perf_counter()
        self._stop.clear()
        if self.bat:
            self._t = threading.Thread(target=self._run, daemon=True)
            self._t.start()
        return self

    def _run(self) -> None:
        while not self._stop.is_set():
            w = power_w(self.bat)
            if w is not None:
                self.samples.append(w)
            self._stop.wait(self.interval)

    def __exit__(self, *exc) -> None:
        self.seconds = time.perf_counter() - self.t0
        self._stop.set()
        if self._t:
            self._t.join()

    @property
    def mean_w(self) -> float | None:
        return statistics.mean(self.samples) if self.samples else None


def idle_power(bat: Path | None, seconds: float) -> float | None:
    print(f"Leerlauf messen ({seconds:.0f} s, bitte nichts tun) …", flush=True)
    with PowerMeter(bat) as m:
        time.sleep(seconds)
    return m.mean_w


# -- llama.cpp (Vulkan) -----------------------------------------------------------------
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_llama_server() -> str | None:
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "atelier/llama.cpp"
    hits = sorted(base.glob("*-vulkan/**/llama-server"))
    return str(hits[-1]) if hits else None


def post(url: str, body: dict, key: str, timeout: float = 600) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def run_vulkan(binary: str, gguf: str, reps: int, bat: Path | None, idle: float | None) -> list[dict]:
    port, key = free_port(), os.urandom(12).hex()
    cmd = [binary, "-m", gguf, "-ngl", "99", "-fa", "on", "-c", "4096", "-np", "1", "--no-webui",
           "--host", "127.0.0.1", "--port", str(port), "--api-key", key]
    log = open(Path(__file__).with_name("vulkan-server.log"), "wb")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(240):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("llama-server startet nicht (siehe vulkan-server.log)")
        body = {"prompt": prompt_text(), "n_predict": GEN_TOKENS, "ignore_eos": True, "cache_prompt": False,
                "temperature": 0.6, "seed": 42}
        post(f"http://127.0.0.1:{port}/completion", {**body, "n_predict": 16}, key)  # warm-up
        out = []
        for i in range(reps):
            with PowerMeter(bat) as m:
                res = post(f"http://127.0.0.1:{port}/completion", body, key)
            t = res.get("timings") or {}
            out.append(row("Vulkan (llama.cpp)", i, t.get("prompt_n"), t.get("prompt_per_second"),
                           t.get("predicted_n"), t.get("predicted_per_second"), m, idle))
        return out
    finally:
        proc.terminate()
        proc.wait(timeout=30)


# -- OpenVINO GenAI (NPU) ---------------------------------------------------------------
def run_openvino(model_dir: str, device: str, reps: int, bat: Path | None, idle: float | None) -> list[dict]:
    import openvino_genai as ov_genai  # only here: the core never imports it

    cache = Path(model_dir) / f".ov-cache-{device.lower()}"
    props = {"CACHE_DIR": str(cache)}
    if device == "NPU":  # static shapes: prompt and answer length must be known when compiling
        props.update(MAX_PROMPT_LEN=1024, MIN_RESPONSE_LEN=GEN_TOKENS)
    print(f"{device}: Modell laden und kompilieren (beim ersten Mal einige Minuten) …", flush=True)
    t0 = time.perf_counter()
    pipe = ov_genai.LLMPipeline(model_dir, device, **props)
    print(f"{device}: geladen in {time.perf_counter() - t0:.0f} s", flush=True)
    cfg = ov_genai.GenerationConfig()
    cfg.max_new_tokens = GEN_TOKENS
    cfg.ignore_eos = True
    if hasattr(cfg, "apply_chat_template"):
        cfg.apply_chat_template = False  # raw prompt, like /completion in llama.cpp
    warm = ov_genai.GenerationConfig()
    warm.max_new_tokens = 16
    pipe.generate(prompt_text(), warm)
    out = []
    for i in range(reps):
        with PowerMeter(bat) as m:
            res = pipe.generate([prompt_text()], cfg)
        pm = res.perf_metrics
        n_in, n_out = pm.get_num_input_tokens(), pm.get_num_generated_tokens()
        ttft_s = pm.get_ttft().mean / 1000
        out.append(row(f"{device} (OpenVINO {ov_genai.__version__})", i, n_in,
                       n_in / ttft_s if ttft_s else None, n_out, pm.get_throughput().mean, m, idle))
    return out


# -- result -----------------------------------------------------------------------------
def row(device: str, rep: int, n_in, pp, n_out, tg, m: PowerMeter, idle: float | None) -> dict:
    r = {"device": device, "rep": rep + 1, "prompt_tokens": n_in, "prompt_tps": pp, "answer_tokens": n_out,
         "answer_tps": tg, "seconds": round(m.seconds, 2), "power_w": m.mean_w, "idle_w": idle}
    if m.mean_w is not None and idle is not None and n_out:
        r["extra_w"] = m.mean_w - idle
        r["joule_per_answer_token"] = (m.mean_w - idle) * m.seconds / n_out  # prompt work included
    return r


def summary(rows: list[dict]) -> None:
    print(f"\n{'Gerät':34} {'Prompt t/s':>10} {'Antwort t/s':>11} {'W gesamt':>9} {'W extra':>8} {'J/Token':>8}")
    for dev in dict.fromkeys(r["device"] for r in rows):
        rs = [r for r in rows if r["device"] == dev]
        med = lambda k: statistics.median([r[k] for r in rs if r.get(k) is not None] or [float("nan")])
        print(f"{dev:34} {med('prompt_tps'):10.0f} {med('answer_tps'):11.1f} {med('power_w'):9.1f} "
              f"{med('extra_w'):8.1f} {med('joule_per_answer_token'):8.3f}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ov-model", help="OpenVINO-IR-Ordner (INT4 symmetrisch, für die NPU exportiert)")
    ap.add_argument("--gguf", help="GGUF desselben Modells für den Vulkan-Vergleich")
    ap.add_argument("--llama-server", default=find_llama_server())
    ap.add_argument("--devices", default="NPU,VULKAN", help="Auswahl aus NPU, GPU (OpenVINO), VULKAN")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--idle-s", type=float, default=30)
    ap.add_argument("--allow-ac", action="store_true", help="auch am Netzteil laufen (dann ohne Strom)")
    ap.add_argument("--out", default=str(Path(__file__).with_name("result.json")))
    a = ap.parse_args()

    bat = battery()
    status = (bat / "status").read_text().strip() if bat else "kein Akku"
    if status != "Discharging" and not a.allow_ac:
        print(f"Akku-Status: {status}. Für die Strommessung Netzteil abziehen (oder --allow-ac).")
        return 2
    meter_bat = bat if status == "Discharging" else None
    idle = idle_power(meter_bat, a.idle_s) if meter_bat else None
    rows: list[dict] = []
    for dev in [d.strip().upper() for d in a.devices.split(",") if d.strip()]:
        try:
            if dev == "VULKAN":
                if not (a.gguf and a.llama_server):
                    raise RuntimeError("--gguf und llama-server nötig")
                rows += run_vulkan(a.llama_server, a.gguf, a.reps, meter_bat, idle)
            else:
                if not a.ov_model:
                    raise RuntimeError("--ov-model nötig")
                rows += run_openvino(a.ov_model, dev, a.reps, meter_bat, idle)
        except Exception as exc:  # noqa: BLE001 - one device failing must not hide the others
            print(f"{dev}: fehlgeschlagen: {exc}", file=sys.stderr)
            rows.append({"device": dev, "error": str(exc)[:500]})
        time.sleep(20)  # cool down between devices, like the bench protocol
    Path(a.out).write_text(json.dumps({"battery": status, "idle_w": idle, "rows": rows}, indent=1))
    summary([r for r in rows if "error" not in r])
    print(f"\nRohdaten: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
