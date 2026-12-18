"""Tempomat test (not part of the Hokusai Bench core; score and report stay unchanged).

Same fixed pattern of 20 requests (~2000 prompt tokens, 300 answer tokens, 15–45 s pause) for
every variant:
  A  2500 MHz throughout
  B  2500 MHz until the first token, then 1800 MHz until the answer ends, 2500 MHz in the pause
  C  like B, decode at 1400 MHz
The clock cap is the xe max_freq file (needs a temporary chmod o+w). Every variant starts cool
(< 60 °C, MMIO-PL1 35 W), the order is reversed in round 2. The model stays loaded the whole time.
At the end (also after errors, Ctrl+C, SIGTERM) max_freq goes back to its original value.

    experiments/npu/.venv/bin/python -I experiments/thermal/tempomat.py
"""

from __future__ import annotations

import argparse
import json
import os
import random
import signal
import statistics
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "npu"))  # own helpers only (-I drops script folders from sys.path)
from npu_suite import HOME, Sampler, Vulkan, _find_gt, _int, big_flags, cool_down, log, power_profile, rapl_uj  # noqa: E402

GGUF = HOME / "llm-bench/models/qwen3.6-35b-a3b-q4ks/Qwen3.6-35B-A3B-UD-Q4_K_S.gguf"
VARIANTS = {"A": 2500, "B": 1800, "C": 1400}  # decode clock cap; prefill and pause always at FULL
FULL = 2500
HOT_C = 88
SENTENCES = [
    "Die Werkstatt liegt am Fluss, und morgens fällt das Licht schräg durch die hohen Fenster.",
    "Auf dem Tisch stehen Gläser mit Pinseln, daneben liegen Skizzen von Vögeln und Booten.",
    "Ein Lehrling reibt Pigmente, während der Meister über Farbe, Fläche und Linie spricht.",
    "Im Hof trocknen Holzplatten, die später geschnitten und mit Druckfarbe bedeckt werden.",
    "Am Abend zählen beide die Abzüge und legen die besten in eine flache Mappe aus Leinen.",
]


def build_requests(n: int, seed: int, words_per_prompt: int) -> list[dict]:
    """Fixed list for all variants: prompt text (different per request, no cache hits) and pause."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        parts, count = [f"Auftrag {i + 1}."], 0
        while count < words_per_prompt:
            s = rng.choice(SENTENCES)
            parts.append(s)
            count += len(s.split())
        text = " ".join(parts) + "\n\nErzähle die Geschichte dieser Werkstatt ausführlich weiter."
        out.append({"i": i + 1, "prompt": text, "pause_s": round(rng.uniform(15, 45), 1)})
    return out


def post_json(url: str, body: dict, key: str) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def tokens(vk: Vulkan, text: str) -> int:
    return len(post_json(f"http://127.0.0.1:{vk.port}/tokenize", {"content": text}, vk.key)["tokens"])


class Clock:
    def __init__(self, path: Path):
        self.path = path
        self.original = _int(path)
        self.switches: list[tuple[float, int]] = []

    def set(self, mhz: int) -> None:
        self.path.write_text(str(mhz))
        self.switches.append((time.perf_counter(), mhz))


def stream_answer(vk: Vulkan, prompt: str, n: int, on_first_token) -> dict:
    """Streaming /completion; on_first_token() runs when the first token arrives (prefill done)."""
    body = {"prompt": prompt, "n_predict": n, "ignore_eos": True, "cache_prompt": False,
            "temperature": 0.6, "seed": 42, "stream": True}
    req = urllib.request.Request(f"http://127.0.0.1:{vk.port}/completion", data=json.dumps(body).encode(),
                                 method="POST", headers={"Content-Type": "application/json",
                                                         "Authorization": f"Bearer {vk.key}"})
    t0 = time.perf_counter()
    t_first, timings = None, {}
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            d = json.loads(line[5:])
            if t_first is None and d.get("content"):
                t_first = time.perf_counter()
                on_first_token()
            if d.get("timings"):
                timings = d["timings"]
    t_end = time.perf_counter()
    return {"t_start": t0, "t_first": t_first, "t_end": t_end,
            "ttft_s": round(t_first - t0, 3) if t_first else None,
            "prompt_n": timings.get("prompt_n"), "prompt_tps": timings.get("prompt_per_second"),
            "predicted_n": timings.get("predicted_n"), "decode_tps": timings.get("predicted_per_second")}


def tel(rows: list[dict], t0: float, t1: float) -> dict:
    rs = [r for r in rows if t0 <= r["t"] <= t1]
    temps = [r["temp"] for r in rs if r.get("temp") is not None]
    mmio = [r["pl1_mmio"] for r in rs if r.get("pl1_mmio") is not None]
    act = [r["act_mhz"] for r in rs if r.get("act_mhz")]
    rp = [r for r in rs if r.get("rapl_uj") is not None]
    j = (rp[-1]["rapl_uj"] - rp[0]["rapl_uj"]) / 1e6 if len(rp) >= 2 and rp[-1]["rapl_uj"] >= rp[0]["rapl_uj"] else None
    pl1 = sum(1 for r in rs if "pl1" in (r.get("throttle") or []))
    return {"temp_max": max(temps, default=None), "mmio_min": min(mmio, default=None),
            "act_mhz": round(statistics.median(act)) if act else None,
            "pl1_pct": round(100 * pl1 / len(rs), 1) if rs else None, "joule": round(j, 1) if j is not None else None}


def run_variant(vk: Vulkan, clock: Clock, name: str, reqs: list[dict], gen: int) -> dict:
    decode = VARIANTS[name]
    clock.set(FULL)
    out = []
    with Sampler() as sm:
        t_var = time.perf_counter()
        for q in reqs:
            clock.set(FULL)  # same writes in every variant, also in A (no-op there)
            r = stream_answer(vk, q["prompt"], gen, lambda: clock.set(decode))
            clock.set(FULL)
            pre = tel(sm.rows, r["t_start"], r["t_first"] or r["t_end"])
            dec = tel(sm.rows, r["t_first"] or r["t_end"], r["t_end"])
            whole = tel(sm.rows, r["t_start"], r["t_end"])
            row = {"i": q["i"], "ttft_s": r["ttft_s"], "prompt_n": r["prompt_n"], "prompt_tps": r["prompt_tps"],
                   "predicted_n": r["predicted_n"], "decode_tps": r["decode_tps"],
                   "total_s": round(r["t_end"] - r["t_start"], 2), "t_start_s": round(r["t_start"] - t_var, 1),
                   "temp_max": whole["temp_max"], "hot": (whole["temp_max"] or 0) >= HOT_C,
                   "mmio_min": whole["mmio_min"], "prefill_act_mhz": pre["act_mhz"], "decode_act_mhz": dec["act_mhz"],
                   "prefill_pl1_pct": pre["pl1_pct"], "decode_pl1_pct": dec["pl1_pct"], "joule": whole["joule"]}
            out.append(row)
            log(f"  {name} #{q['i']:>2}: TTFT {row['ttft_s']} s · Decode {row['decode_tps']:.1f} t/s · "
                f"{row['prefill_act_mhz']}/{row['decode_act_mhz']} MHz · {row['temp_max']} °C · "
                f"MMIO-PL1 ≥ {row['mmio_min']} W · {row['joule']} J")
            time.sleep(q["pause_s"])
    var_j = sm.rapl_j
    return {"variant": name, "decode_mhz": decode, "requests": out, "seconds": round(sm.seconds, 1),
            "joule_total": round(var_j, 1) if var_j is not None else None, "telemetry": sm.summary()}


def summarize(v: dict) -> dict:
    rs = v["requests"]
    ttft = [r["ttft_s"] for r in rs]
    k = max(1, len(rs) // 4)
    toks = sum((r["predicted_n"] or 0) + (r["prompt_n"] or 0) for r in rs)
    slow = max(rs, key=lambda r: r["total_s"])
    return {"variant": v["variant"], "round": v["round"], "decode_mhz": v["decode_mhz"],
            "ttft_mean": round(statistics.fmean(ttft), 3), "ttft_first": round(statistics.fmean(ttft[:k]), 3),
            "ttft_last": round(statistics.fmean(ttft[-k:]), 3), "ttft_max": max(ttft),
            "decode_tps_mean": round(statistics.fmean(r["decode_tps"] for r in rs), 2),
            "total_s_mean": round(statistics.fmean(r["total_s"] for r in rs), 2),
            "slowest": {"i": slow["i"], "total_s": slow["total_s"], "ttft_s": slow["ttft_s"]},
            "hot_requests": sum(r["hot"] for r in rs), "temp_max": max(r["temp_max"] or 0 for r in rs),
            "mmio_min": min((r["mmio_min"] for r in rs if r["mmio_min"] is not None), default=None),
            "joule_total": v["joule_total"], "joule_requests": round(sum(r["joule"] or 0 for r in rs), 1),
            "j_per_token_requests": round(sum(r["joule"] or 0 for r in rs) / toks, 4) if toks else None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--requests", type=int, default=20)
    ap.add_argument("--prompt-tokens", type=int, default=2000)
    ap.add_argument("--gen", type=int, default=300)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--variants", default="ABC")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--cool-temp", type=float, default=60)
    ap.add_argument("--cool-max", type=float, default=900)
    ap.add_argument("--gguf", default=str(GGUF))
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(1))
    gt = _find_gt()
    path = gt / "max_freq" if gt else None
    if path is None or not os.access(path, os.W_OK):
        raise SystemExit(f"max_freq nicht schreibbar: sudo chmod o+w {path}")
    if rapl_uj() is None:
        log("Hinweis: RAPL nicht lesbar, Energie fehlt.")
    clock = Clock(path)
    if clock.original != FULL:
        raise SystemExit(f"max_freq steht auf {clock.original}, erwartet {FULL}. Erst zurücksetzen.")
    flags = big_flags()
    out_path = HERE / f"result-tempomat{'-' + a.label if a.label else ''}.json"
    res: dict = {"mode": "tempomat", "model": Path(a.gguf).name, "flags": flags, "power_profile": power_profile(),
                 "variants": {k: VARIANTS[k] for k in a.variants}, "full_mhz": FULL, "runs": []}
    try:
        log(f"Modell laden: {Path(a.gguf).name} {' '.join(flags)} …")
        with Vulkan(Path(a.gguf), flags, ctx=8192) as vk:
            # Calibrate words per prompt so the prompt has ~prompt_tokens tokens.
            words = 1400
            for _ in range(4):
                n = tokens(vk, build_requests(1, a.seed, words)[0]["prompt"])
                words = int(words * a.prompt_tokens / n)
            reqs = build_requests(a.requests, a.seed, words)
            res["prompt_tokens"] = [tokens(vk, q["prompt"]) for q in reqs]
            res["pauses_s"] = [q["pause_s"] for q in reqs]
            log(f"{len(reqs)} Anfragen · Prompt {min(res['prompt_tokens'])}–{max(res['prompt_tokens'])} Token · "
                f"Antwort {a.gen} · Pausen {sum(res['pauses_s']):.0f} s gesamt")
            for rnd in range(1, a.rounds + 1):
                order = a.variants if rnd % 2 else a.variants[::-1]
                for name in order:
                    clock.set(FULL)
                    cool = cool_down(a.cool_temp, a.cool_max)
                    log(f"Runde {rnd} · Variante {name} (Decode {VARIANTS[name]} MHz) · abgekühlt nach "
                        f"{cool['waited_s']} s auf {cool['temp']} °C, PL1 {cool['pl1']}")
                    v = run_variant(vk, clock, name, reqs, a.gen)
                    v.update(round=rnd, cool=cool)
                    res["runs"].append(v)
                    s = summarize(v)
                    log(f"  → {name}: TTFT Mittel {s['ttft_mean']} s (früh {s['ttft_first']}, spät {s['ttft_last']}, "
                        f"max {s['ttft_max']}) · Decode {s['decode_tps_mean']} t/s · langsamste #{s['slowest']['i']} "
                        f"{s['slowest']['total_s']} s · ≥{HOT_C} °C: {s['hot_requests']} · Energie {s['joule_total']} J")
                    res["summary"] = [summarize(r) for r in res["runs"]]
                    out_path.write_text(json.dumps(res, indent=1))  # keep every finished variant
    finally:
        try:
            path.write_text(str(FULL))
            time.sleep(1)
        except OSError as exc:
            log(f"Zurücksetzen fehlgeschlagen: {exc}")
        now = _int(path)
        res["max_freq_restored"] = now
        res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        if res["runs"]:
            out_path.write_text(json.dumps(res, indent=1))
        log(f"max_freq jetzt {now} MHz" + (" (Original, OK)" if now == FULL else f" – NICHT {FULL}!"))
        print(f"\nErinnerung:\n  sudo chmod o-w {path}\n  sudo chmod o-r /sys/class/powercap/intel-rapl:0/energy_uj"
              + ("" if now == FULL else f"\n  echo {FULL} | sudo tee {path}"), flush=True)
    log(f"Rohdaten: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
