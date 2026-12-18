"""Round 5 "clock per phase" (not part of the Hokusai Bench core; score and report stay unchanged).

H1: decode barely depends on the iGPU clock, prefill strongly. For every clock cap (xe max_freq)
llama-bench measures prefill (-p 2048 -n 0) and decode (-p 0 -n 256) separately, each from a cool
state (< 60 °C, MMIO-PL1 back at 35 W) and with a load window under ~30 s, so neither PL1
(32 s window) nor the 88 °C regulation kicks in. Two rounds, the second in reverse order.

Per stage and phase: t/s, actual clock (act_freq), package power (RAPL), J/token, °C/s.

The clock cap is set by the user with sudo. If max_freq is writable (temporary chmod o+w) the script
sets it itself and restores the original value at the end; otherwise it prints the command and waits
until the file shows the wanted value.

    experiments/npu/.venv/bin/python -I experiments/thermal/clock_phase.py
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "npu"))  # own helpers only (-I drops script folders from sys.path)
from npu_suite import (HOME, REVOKE, Sampler, _find_gt, _int, _pkg_temp, big_flags, cool_down,  # noqa: E402
                       find_llama_server, log, pl1_w, power_profile, rapl_uj)

GGUF = HOME / "llm-bench/models/qwen3.6-35b-a3b-q4ks/Qwen3.6-35B-A3B-UD-Q4_K_S.gguf"
CLOCKS = [1000, 1400, 1800, 2200, 2500]
PHASES = {"prefill": (2048, 0), "decode": (0, 256)}
WINDOW_S = 25  # target load time incl. warm-up, below the 32 s PL1 window
REF_TPS = {"prefill": 830.0, "decode": 32.0}  # llama-bench at 2500 MHz, cool, only to pick repetitions


def reps_for(phase: str, mhz: int) -> int:
    """Repetitions so that warm-up + reps stay near WINDOW_S. Pessimistic: prefill scales linearly
    with the clock, decode with 40 % of it. Prefill warm-up runs the full batch, decode warm-up 1 token."""
    p, n = PHASES[phase]
    if phase == "prefill":
        rep_s = p / (REF_TPS["prefill"] * mhz / 2500)
        return max(2, min(8, int(WINDOW_S / rep_s) - 1))
    rep_s = n / (REF_TPS["decode"] * (0.6 + 0.4 * mhz / 2500))
    return max(2, min(5, int(WINDOW_S / rep_s)))


# -- clock cap --------------------------------------------------------------------------
def max_freq_file() -> Path:
    gt = _find_gt()
    if gt is None:
        raise SystemExit("Kein xe-Taktordner gefunden (…/tile0/gt0/freq0).")
    return gt / "max_freq"


def set_cap(path: Path, mhz: int, timeout_s: float = 1800) -> None:
    if os.access(path, os.W_OK):
        path.write_text(str(mhz))
    else:
        log(f"Bitte setzen: echo {mhz} | sudo tee {path}")
    t0 = time.time()
    while _int(path) != mhz:
        if time.time() - t0 > timeout_s:
            raise SystemExit(f"max_freq steht nicht auf {mhz} MHz.")
        time.sleep(1)


# -- one llama-bench test ---------------------------------------------------------------
def slope(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else None


def window_stats(rows: list[dict], t0: float, t1: float) -> dict:
    """Telemetry inside the measured window [t0, t1] (the timed repetitions, without load/warm-up)."""
    rs = [r for r in rows if t0 <= r["t"] <= t1]
    out: dict = {"samples": len(rs)}
    rp = [r for r in rs if r.get("rapl_uj") is not None]
    if len(rp) >= 2 and rp[-1]["rapl_uj"] >= rp[0]["rapl_uj"]:
        out["chip_w"] = round((rp[-1]["rapl_uj"] - rp[0]["rapl_uj"]) / 1e6 / (rp[-1]["t"] - rp[0]["t"]), 2)
    act = [r["act_mhz"] for r in rs if r.get("act_mhz")]
    if act:
        out.update(act_mhz_median=round(statistics.median(act)), act_mhz_min=min(act), act_mhz_max=max(act))
    tm = [(r["t"], r["temp"]) for r in rs if r.get("temp") is not None]
    s = slope([t for t, _ in tm], [v for _, v in tm])
    out["temp_c_per_s"] = round(s, 3) if s is not None else None
    out["temp_start"], out["temp_end"] = (tm[0][1], tm[-1][1]) if tm else (None, None)
    reasons: dict[str, int] = {}
    for r in rs:
        for name in r.get("throttle") or []:
            reasons[name] = reasons.get(name, 0) + 1
    out["throttle_pct"] = {k: round(100 * v / len(rs), 1) for k, v in sorted(reasons.items())} if rs else {}
    out["pl1_mmio"] = sorted({r["pl1_mmio"] for r in rs if r.get("pl1_mmio") is not None})
    return out


def bench(phase: str, mhz: int, flags: list[str], idle_s: float) -> dict:
    p, n = PHASES[phase]
    reps = reps_for(phase, mhz)
    binary = str(Path(find_llama_server()).with_name("llama-bench"))
    # Line-buffered stdout: in a pipe the result line would otherwise only arrive when the process
    # exits, after freeing the model, and the window would end too late.
    cmd = ["stdbuf", "-oL", binary, "-m", str(GGUF), "-ngl", "99", "-fa", "on", *flags, "-p", str(p), "-n", str(n),
           "-r", str(reps), "-o", "jsonl"]
    with Sampler() as idle:
        time.sleep(idle_s)
    idle_w = idle.rapl_j / idle.seconds if idle.rapl_j is not None else None
    result, t_line = None, None
    with Sampler() as sm:
        t_start = time.perf_counter()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        for line in proc.stdout:  # the result line is printed right after the last repetition
            line = line.strip()
            if line.startswith("{"):
                result, t_line = json.loads(line), time.perf_counter()
        proc.wait()
        t_exit = time.perf_counter()
    if proc.returncode or result is None:
        raise RuntimeError(f"llama-bench fehlgeschlagen ({proc.returncode}): {' '.join(cmd)}")
    run_s = sum(result["samples_ns"]) / 1e9
    t0 = t_line - run_s
    tokens = reps * (p or n)
    tel = window_stats(sm.rows, t0, t_line)
    out = {"phase": phase, "cap_mhz": mhz, "reps": reps, "tps": round(result["avg_ts"], 2),
           "tps_stddev": round(result.get("stddev_ts", 0), 2), "samples_ts": result.get("samples_ts"),
           "window_s": round(run_s, 1), "load_and_warmup_s": round(t0 - t_start, 1),
           "exit_s": round(t_exit - t_line, 1), "tokens": tokens, "idle_w": round(idle_w, 2) if idle_w else None,
           **tel, "build": result.get("build_commit")}
    if tel.get("chip_w") is not None:
        out["j_per_token"] = round(tel["chip_w"] * run_s / tokens, 4)
        if idle_w is not None:
            out["extra_j_per_token"] = round((tel["chip_w"] - idle_w) * run_s / tokens, 4)
    held = out.get("act_mhz_max") is None or out["act_mhz_max"] <= mhz + 50
    out["cap_held"] = held
    return out


def summary(runs: list[dict]) -> list[dict]:
    rows = []
    for phase in PHASES:
        for mhz in CLOCKS:
            rs = [r for r in runs if r["phase"] == phase and r["cap_mhz"] == mhz]
            if not rs:
                continue
            med = lambda k: (round(statistics.median(v), 3) if (v := [r[k] for r in rs if r.get(k) is not None])
                             else None)
            rows.append({"phase": phase, "cap_mhz": mhz, "n": len(rs), "tps": med("tps"),
                         "act_mhz": med("act_mhz_median"), "chip_w": med("chip_w"), "j_per_token": med("j_per_token"),
                         "extra_j_per_token": med("extra_j_per_token"), "temp_c_per_s": med("temp_c_per_s"),
                         "cap_held": all(r["cap_held"] for r in rs)})
    for phase in PHASES:  # relative to the highest cap: t/s and power per step
        top = next((r for r in rows if r["phase"] == phase and r["cap_mhz"] == max(CLOCKS)), None)
        for r in rows:
            if top and r["phase"] == phase and top["tps"] and r["tps"]:
                r["tps_vs_top_pct"] = round(100 * r["tps"] / top["tps"], 1)
                if top.get("chip_w") and r.get("chip_w"):
                    r["chip_w_vs_top_pct"] = round(100 * r["chip_w"] / top["chip_w"], 1)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--idle", type=float, default=10, help="Leerlauf direkt vor jedem Test (s)")
    ap.add_argument("--cool-temp", type=float, default=60)
    ap.add_argument("--cool-max", type=float, default=900)
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    import signal  # SIGTERM/SIGHUP as SystemExit, so the finally block restores max_freq
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(1))
    if subprocess.run(["pgrep", "-f", "bench models pull"], capture_output=True).returncode == 0:
        raise SystemExit("Ein Download läuft noch. Erst beenden oder pausieren.")
    if rapl_uj() is None:
        raise SystemExit("RAPL nicht lesbar: sudo chmod o+r /sys/class/powercap/intel-rapl:0/energy_uj")
    cap_file = max_freq_file()
    original = _int(cap_file)
    flags = big_flags()
    log(f"max_freq original: {original} MHz ({cap_file}) · min_freq {_int(cap_file.with_name('min_freq'))} MHz")
    log(f"Modell {GGUF.name} · Flags {' '.join(flags)} · Profil {power_profile()}")
    runs: list[dict] = []
    res = {"mode": "clock_phase", "model": GGUF.name, "flags": flags, "power_profile": power_profile(),
           "max_freq_file": str(cap_file), "max_freq_original": original, "runs": runs}
    path = HERE / f"result-clock-phase{'-' + a.label if a.label else ''}.json"
    try:
        for rnd in range(1, a.rounds + 1):
            clocks = CLOCKS if rnd % 2 else CLOCKS[::-1]
            phases = list(PHASES) if rnd % 2 else list(PHASES)[::-1]
            for mhz in clocks:
                set_cap(cap_file, mhz)
                for phase in phases:
                    cool = cool_down(a.cool_temp, a.cool_max)
                    log(f"Runde {rnd} · {mhz} MHz · {phase} · abgekühlt nach {cool['waited_s']} s "
                        f"auf {cool['temp']} °C, PL1 {cool['pl1']}")
                    r = bench(phase, mhz, flags, a.idle)
                    r.update(round=rnd, cool=cool)
                    runs.append(r)
                    path.write_text(json.dumps(res, indent=1))  # keep every finished test
                    log(f"  {r['tps']} t/s · {r.get('act_mhz_median')} MHz ({r.get('act_mhz_min')}–"
                        f"{r.get('act_mhz_max')}) · {r.get('chip_w')} W · {r.get('j_per_token')} J/Token · "
                        f"{r['temp_c_per_s']} °C/s · Fenster {r['window_s']} s (+{r['load_and_warmup_s']} s "
                        f"Laden/Aufwärmen) · PL1 {r['pl1_mmio']} · Drossel {r['throttle_pct']}"
                        + ("" if r["cap_held"] else " · GRENZE NICHT GEHALTEN"))
    finally:
        if os.access(cap_file, os.W_OK) and original:
            cap_file.write_text(str(original))
            time.sleep(1)
        now = _int(cap_file)
        res["max_freq_restored"] = now
        log(f"max_freq jetzt {now} MHz" + (" (Original, OK)" if now == original
                                           else f" – NICHT das Original {original}!"))
        print(f"\nErinnerung:\n  sudo chmod o-w {cap_file}\n  sudo chmod o-r /sys/class/powercap/intel-rapl:0/energy_uj"
              + ("" if now == original else f"\n  echo {original} | sudo tee {cap_file}"), flush=True)
    res["summary"] = summary(runs)
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    path.write_text(json.dumps(res, indent=1))
    for r in res["summary"]:
        log(f"{r['phase']:>7} {r['cap_mhz']:>4} MHz: {r['tps']} t/s ({r.get('tps_vs_top_pct')} %) · "
            f"{r['act_mhz']} MHz · {r['chip_w']} W ({r.get('chip_w_vs_top_pct')} %) · {r['j_per_token']} J/Token · "
            f"{r['temp_c_per_s']} °C/s")
    log(f"Rohdaten: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
