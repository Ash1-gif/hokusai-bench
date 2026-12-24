"""Suite A: speed with llama-bench (local GGUF) and streamed requests (any server)."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from atelier.client import ChatClient
from atelier.tasks.builders import filler_text


def llama_bench(binary: str, model: dict, cfg: dict, bench_args: list[str], prompt_tokens: int,
                gen_tokens: int, depths: list[int], reps: int, log_path: Path,
                timeout_s: float = 1800, env: dict[str, str] | None = None,
                ngl: int | None = None, op_offload: bool = True) -> list[dict[str, Any]]:
    """Run llama-bench and return one entry per test (pp/tg × depth). ngl fixes the GPU layers.
    op_offload=False passes -nopo 1: big prompt batches then stay on the device of their layer.
    Otherwise llama.cpp moves them to the GPU even at -ngl 0, and pp@ngl0 is no CPU value (#11)."""
    from atelier.models import cpu_tensor_args, gpu_bytes, lazy_safe, needs_split

    size = gpu_bytes(model) or (Path(model["path"]).stat().st_size if Path(model["path"]).exists() else 0)
    # Too big for the graphics card's own memory: llama-bench fits the layers itself (1 GB margin).
    # The tuning may set its own margin; llama-bench would run both values.
    if ngl is not None:
        gpu = ["-ngl", str(ngl)]
    elif "-fitt" in bench_args:
        gpu = []
    elif needs_split(int(size)):
        gpu = ["-fitt", "1024"]
    else:
        gpu = ["-ngl", str(cfg["server"]["ngl"])]
    if not op_offload:
        gpu += ["-nopo", "1"]
    cmd = [binary, "-m", model["path"], *gpu, *cpu_tensor_args(model),
           "-fa", "1" if cfg["server"]["flash_attn"] == "on" else "0",
           "-p", str(prompt_tokens), "-n", str(gen_tokens),
           "-d", ",".join(str(d) for d in depths), "-r", str(reps), "-o", "json",
           *lazy_safe(model, bench_args)]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "wb") as log:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=log, timeout=timeout_s,
                           env={**os.environ, **(env or {})})
    if p.returncode != 0:
        tail = log_path.read_text(errors="replace", encoding="utf-8").splitlines()[-6:]
        raise RuntimeError("llama-bench fehlgeschlagen: " + " | ".join(tail))
    data = json.loads(p.stdout.decode() or "[]")
    out = []
    for t in data:
        is_pp = t.get("n_prompt", 0) > 0 and t.get("n_gen", 0) == 0
        kind = "pp" if is_pp else "tg"
        n = t["n_prompt"] if is_pp else t["n_gen"]
        out.append({
            "case": f"{kind}{n}@d{t.get('n_depth', 0)}",
            "kind": kind,
            "tps": t.get("avg_ts"),
            "tps_stddev": t.get("stddev_ts") if reps > 1 else None,
            "reps": len(t.get("samples_ts") or []) or reps,
            "build": t.get("build_commit"),
        })
    return out


def offload_levels(block_count: int | None, fractions: list[float]) -> list[int]:
    """GPU layer counts for the offload curve: shares of the model's layers, without duplicates.
    The last value 999 means "all layers" (llama.cpp caps it at the real count)."""
    n = int(block_count or 0)
    out: list[int] = []
    for f in fractions:
        lvl = 999 if f >= 1 else (round(n * f) if n else None)
        if lvl is not None and lvl not in out:
            out.append(lvl)
    return out


STREAM_CASES = {
    "kurz": ("Erkläre in einem Satz, was Pixel-Art ist.", 0, 80),
    "prompt4k": ("Fasse den Text oben in einem Satz zusammen.", 4096, 80),
    # Context curve: same question after a growing text; the time to the first token shows the prompt cost.
    "ctx1k": ("Fasse den Text oben in einem Satz zusammen.", 1024, 40),
    "ctx4k": ("Fasse den Text oben in einem Satz zusammen.", 4096, 40),
    "ctx16k": ("Fasse den Text oben in einem Satz zusammen.", 16384, 40),
    "antwort600": ("Schreibe eine Geschichte mit etwa 600 Wörtern über einen Drachen, der Pixel-Art malt. "
                   "Schreibe nur die Geschichte.", 0, 1100),
}


def stream_case(client: ChatClient, case: str, cfg: dict, reasoning: str) -> dict[str, Any]:
    prompt, ctx_tokens, max_tokens = STREAM_CASES[case]
    if ctx_tokens:
        prompt = f"<text>\n{filler_text(int(ctx_tokens * 3.6), seed=3)}\n</text>\n\n{prompt}"
    proto = cfg["protocol"]
    # No prompt cache: a repeated attempt must read the whole text again, or the prompt speed is fake.
    res = client.chat([{"role": "user", "content": prompt}], max_tokens=max_tokens,
                      temperature=proto["temperature"], seed=proto["seed"], reasoning=reasoning,
                      deadline=time.perf_counter() + proto["task_timeout_s"],
                      extra={"cache_prompt": False} if ctx_tokens else None)
    return {"case": case, "completion": res}


def sustained(client: ChatClient, seconds: float, window_s: float) -> dict[str, Any]:
    """Generate without stopping for `seconds` and measure t/s per window."""
    body = {"messages": [{"role": "user", "content":
                          "Erzähle eine endlose, ausführliche Geschichte über eine Galerie voller Pixel-Bilder."}],
            "max_tokens": 100000, "stream": True, "ignore_eos": True, "temperature": 0.8,
            "chat_template_kwargs": {"enable_thinking": False}}
    times: list[float] = []
    t0 = time.perf_counter()
    with client.http.stream("POST", f"{client.base_url}/v1/chat/completions", json=body) as r:
        for line in r.iter_lines():
            if not line.startswith("data:") or line.endswith("[DONE]"):
                continue
            now = time.perf_counter() - t0
            times.append(now)
            if now >= seconds:
                break
    if len(times) < 10:
        raise RuntimeError("Dauerlast: zu wenige Tokens empfangen")
    start = times[0]
    windows = []
    edge = start
    while edge + window_s <= times[-1] + 1e-9:
        n = sum(1 for t in times if edge <= t < edge + window_s)
        windows.append(round(n / window_s, 2))
        edge += window_s
    first, last = windows[0] if windows else None, windows[-1] if windows else None
    drop = round(100 * (first - last) / first, 1) if first and last else None
    return {"windows_tps": windows, "first_tps": first, "last_tps": last, "drop_percent": drop,
            "tokens": len(times), "seconds": round(times[-1], 1)}
