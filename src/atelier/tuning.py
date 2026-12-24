"""Auto-tuning for local GGUF models: find the fastest start options (M2).

Each candidate is a short llama-bench run. The objective is the time of a typical agent
turn: 4096 prompt tokens plus 256 answer tokens. The winner is stored per model file,
device and llama.cpp version, and used for all later runs.

Search in stages instead of the full grid:
1. GPU memory limit × MoE offload (`-ncmoe`), load mode `none`, KV cache f16.
   On shared-memory GPUs (Intel iGPU with Mesa ANV) the driver caps the GPU heap at 75 % of RAM.
   `ANV_SYS_MEM_LIMIT` (percent) lifts that cap for the llama.cpp process only. Offloading experts
   with -ncmoe saves no physical memory there, it only works around the cap, at a speed cost.
2. Load mode (`-lm none` vs `mmap`) with the stage-1 winner.
3. KV cache q8_0 vs f16: q8_0 halves the context memory and wins unless it costs > 3 % speed.

4. CPU threads (`-t`), only when the CPU does real work: llama.cpp without a GPU, or MoE experts
   offloaded to the CPU (-ncmoe > 0). llama.cpp's own default can be far off (2 of 16 threads seen
   on a hybrid Intel CPU). Candidates: performance cores, physical cores, half of them, all logical
   CPUs, plus llama.cpp's default. Shorter prompt (512 tokens) because CPU prompts are slow.

Graphics card with its own memory, model too big for it (models.needs_split): stage 1 is another one.
The part on the card decides the speed. llama.cpp works out the split itself for a given margin
(`-fitt`, MiB that stay free on the card, context included), so the search only measures which margin
and which block size (`-ub`) are fastest. The big block size makes reading long prompts faster, because
experts in RAM are copied to the card once per block, but it needs graphics memory. Only the margin and
the block size are stored, never layer numbers: the server splits again at every start, for the
graphics memory that is free then.

Models with an n-gram table (Qwen4, `cpu_tensor_bytes`): load mode is always mmap with lazy mode
(models.cpu_tensor_args). `-lm none` reads the whole 10+ GB table into memory the kernel cannot
free; in a short llama-bench it looked faster, the server was then killed for lack of memory.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from atelier.config import data_dir
from atelier.detect import system
from atelier.speed import llama_bench

# 3: models with an n-gram table are tuned with mmap + lazy mode only; v2 entries had chosen
# `-lm none` for them. All models are tuned again once.
TUNING_VERSION = 3
OBJECTIVE = "Zeit für 4096 Prompt-Tokens + 256 Antwort-Tokens"
HEAP_ENV = "ANV_SYS_MEM_LIMIT"


def turn_seconds(pp: float | None, tg: float | None) -> float | None:
    if not pp or not tg:
        return None
    return 4096 / pp + 256 / tg


def model_key(model: dict, llama: dict | None, device_hash: str) -> str:
    mtime = int(Path(model["path"]).stat().st_mtime) if Path(model["path"]).exists() else 0
    return (f"v{TUNING_VERSION}|{model['name']}|{model['file_size']}|{mtime}|"
            f"{(llama or {}).get('commit')}|{device_hash}")


class TuningStore:
    def __init__(self) -> None:
        self.path = data_dir() / "tuning.json"
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str) -> dict[str, Any] | None:
        return self.data.get(key)

    def put(self, key: str, value: dict[str, Any]) -> None:
        self.data[key] = value
        self.path.write_text(json.dumps(self.data, indent=1), encoding="utf-8")


def heap_candidates(model: dict, cfg: dict, llama: dict) -> tuple[list[int], list[str]]:
    """GPU memory limits (percent of RAM; 0 = driver default) that are worth and safe to try."""
    notes: list[str] = []
    if not llama.get("anv_uma"):
        return [0], notes
    wanted = [int(p) for p in cfg["tuning"].get("heap_percent", [0, 85, 90])]
    avail = system.mem_available_mb()
    total = system.mem_total_mb()
    from atelier.models import gpu_bytes
    need = gpu_bytes(model) / 2**20 * 1.05  # an n-gram table stays off the GPU heap
    reserve = int(cfg["tuning"].get("ram_reserve_mb", 1536))
    if total and need < 0.9 * 0.75 * total:
        return [0], notes  # fits comfortably under the driver default: a higher limit cannot help
    out = []
    for p in wanted:
        if p == 0:
            out.append(0)
            continue
        if avail is not None and need + reserve > avail:
            notes.append(f"{HEAP_ENV}={p} übersprungen: nur {avail / 1024:.1f} GB RAM frei, "
                         f"Modell braucht {need / 1024:.1f} GB + {reserve / 1024:.1f} GB Reserve")
            continue
        if total and p * total / 100 < need:
            notes.append(f"{HEAP_ENV}={p} übersprungen: Grenze zu klein für das Modell")
            continue
        out.append(p)
    return out or [0], notes


def tuned_env(heap: int) -> dict[str, str]:
    return {HEAP_ENV: str(heap)} if heap else {}


def cpu_only(llama: dict) -> bool:
    """llama.cpp sees no GPU: everything runs on the CPU."""
    return not llama.get("devices")


def thread_candidates(cores: dict[str, int | None]) -> list[int]:
    """Thread counts worth a try (0 = llama.cpp default). At most five llama-bench runs."""
    logical = int(cores.get("logical") or 0)
    physical = int(cores.get("physical") or 0) or logical
    perf = int(cores.get("performance") or 0)
    wanted = [perf, physical // 2 if not perf else 0, physical, logical]
    out = [0]
    for n in wanted:
        if n >= 1 and n not in out:
            out.append(n)
    return out


def needs_thread_stage(llama: dict, chosen: dict | None) -> bool:
    return cpu_only(llama) or bool((chosen or {}).get("split")) or int((chosen or {}).get("ncmoe") or 0) > 0


SPLITS = ((1024, 512), (1024, 2048), (512, 2048))  # (margin in MiB, block size); the first is what llama.cpp does alone


def split_flags(split: tuple[int, int] | None, ctx: int = 0) -> list[str]:
    """ctx: only for llama-bench, which else plans for its own tiny context. The server knows its context."""
    if not split:
        return []
    margin, block = split
    return ["-fitt", str(margin), *(["-fitc", str(ctx)] if ctx else []), "-b", "2048", "-ub", str(block)]


def stale(entry: dict | None, llama: dict, model: dict | None = None) -> bool:
    """Stored tuning from before the thread stage, on a PC where the CPU does the work, or from before
    the split search, for a model that does not fit on the graphics card."""
    from atelier.models import crowded, has_cpu_tensors
    c = (entry or {}).get("chosen")
    if c and model and not cpu_only(llama) and not has_cpu_tensors(model) and crowded(model, 32768) and "split" not in c:
        return True
    return bool(c) and "threads" not in c and needs_thread_stage(llama, c)


def flags_for(lm: str, ncmoe: int, kv: str, is_moe: bool,
              lazy: bool = False, threads: int = 0, split: tuple[int, int] | None = None,
              ctx: int = 0) -> tuple[list[str], list[str]]:
    """lazy: model with an n-gram table, the load mode comes from models.cpu_tensor_args (mmap).
    threads: 0 = llama.cpp default (no -t)."""
    bench = [] if lazy else ["-lm", lm]
    server = [] if lazy else ["-lm", lm]
    if threads:
        bench += ["-t", str(threads)]
        server += ["-t", str(threads)]
    if split:  # llama.cpp only fits what is not set by hand, so no -ncmoe here
        bench += split_flags(split, ctx)
        server += split_flags(split)
    elif is_moe:
        bench += ["-ncmoe", str(ncmoe)]
        server += ["--n-cpu-moe", str(ncmoe)]
    if kv != "f16":
        bench += ["-ctk", kv, "-ctv", kv]
        server += ["-ctk", kv, "-ctv", kv]
    return bench, server


def tune(model: dict, cfg: dict, llama: dict, log_dir: Path, gpu_total_mb: int | None,
         progress: Callable[[str], None] = lambda s: None,
         on_trial: Callable[[dict[str, Any], bool], None] = lambda t, done: None) -> dict[str, Any]:
    """on_trial: called before (done=False) and after (done=True) every measurement."""
    from atelier.models import crowded, has_cpu_tensors
    tcfg = cfg["tuning"]
    is_moe = bool(model.get("is_moe"))
    lazy = has_cpu_tensors(model)
    load_modes = ["mmap"] if lazy else list(tcfg["load_modes"])
    ctx = int(cfg["server"]["ctx_size"])
    splits = not cpu_only(llama) and not lazy and crowded(model, ctx)  # with a table --fit does not work, see models.split_by_hand
    trials: list[dict[str, Any]] = []
    t0 = time.perf_counter()
    heaps, notes = heap_candidates(model, cfg, llama)
    for n in notes:
        progress(n)

    def trial(lm: str, ncmoe: int, kv: str, heap: int, threads: int = 0,
              prompt_tokens: int = 2048, split: tuple[int, int] | None = None) -> dict[str, Any]:
        bench_args, _ = flags_for(lm, ncmoe, kv, is_moe, lazy, threads, split, ctx)
        label = " ".join(bench_args or ["-lm", lm]) + (f" {HEAP_ENV}={heap}" if heap else "")
        progress(f"Tuning {model['name']}: {label}")
        t: dict[str, Any] = {"load_mode": lm, "ncmoe": ncmoe, "kv": kv, "heap_percent": heap}
        part = f"-s{split[0]}-{split[1]}" if split else ""
        if split:
            t["split"] = list(split)
        if threads or prompt_tokens != 2048:
            t["threads"] = threads
        on_trial(t, False)
        try:
            res = llama_bench(llama["bench"], model, cfg, bench_args, prompt_tokens=prompt_tokens, gen_tokens=64,
                              depths=[0], reps=1, env=tuned_env(heap),
                              log_path=log_dir / f"tune-{model['name']}-{lm}-{ncmoe}-{kv}-{heap}-t{threads}{part}.log",
                              timeout_s=900)
            pp = next((r["tps"] for r in res if r["kind"] == "pp"), None)
            tg = next((r["tps"] for r in res if r["kind"] == "tg"), None)
            t.update(pp_tps=pp, tg_tps=tg, turn_s=turn_seconds(pp, tg), ok=True)
        except Exception as exc:  # OOM or crash: this candidate does not fit
            t.update(ok=False, error=str(exc)[:200])
        trials.append(t)
        on_trial(t, True)
        return t

    def best_of(ts: list[dict]) -> dict | None:
        ok = [t for t in ts if t.get("turn_s")]
        return min(ok, key=lambda t: t["turn_s"]) if ok else None

    # Stage 1: memory limit × MoE offload.
    # Without a GPU every expert is on the CPU anyway: -ncmoe changes nothing there.
    ncmoe_values = sorted(set(int(n) for n in tcfg["ncmoe"])) if is_moe and not cpu_only(llama) else [0]
    stage1 = [trial(load_modes[0], 0, "f16", 0, split=s) for s in SPLITS] if splits else []
    for heap in [] if splits else heaps:
        best_here = None
        for n in ncmoe_values:
            t = trial(load_modes[0], n, "f16", heap)
            stage1.append(t)
            if t.get("turn_s") is None:
                continue  # did not fit: offload more
            if best_here is not None and t["turn_s"] > best_here * 1.03:
                break  # fits already; more offloading only costs speed
            best_here = t["turn_s"] if best_here is None else min(best_here, t["turn_s"])
    win = best_of(stage1)
    split = tuple(win["split"]) if win and win.get("split") else None
    if win is None:
        err = next((t["error"] for t in stage1 if t.get("error")), "keine Messwerte")
        raise RuntimeError(f"Tuning: keine Startoption lief erfolgreich. Letzter Fehler: {err}")

    # Stage 2: load mode.
    for lm in load_modes:
        if lm != win["load_mode"]:
            trial(lm, win["ncmoe"], "f16", win["heap_percent"], split=split)
    win = best_of(trials)

    # Stage 3: KV cache type (prefer the smaller cache unless it is clearly slower).
    for kv in tcfg.get("kv_types", ["f16", "q8_0"]):
        if kv != "f16":
            t = trial(win["load_mode"], win["ncmoe"], kv, win["heap_percent"], split=split)
            if t.get("turn_s") and t["turn_s"] <= win["turn_s"] * 1.03:
                win = t

    # Stage 4: CPU threads, only when the CPU does the work. All candidates at the same prompt
    # length (the default as baseline), so they compare with each other, not with stage 1-3.
    threads = 0
    if needs_thread_stage(llama, win):
        cores = system.cpu_cores()
        stage4 = [trial(win["load_mode"], win["ncmoe"], win["kv"], win["heap_percent"], threads=n,
                        prompt_tokens=2048 if splits else 512, split=split) for n in thread_candidates(cores)] if not splits else []
        # Card and RAM together: the number of threads changed under 5 % (GTX 1660 Super, i7-10700), so one trial is enough.
        few = cores.get("performance") or cores.get("physical")
        if splits and few:
            stage4 = [win, trial(win["load_mode"], win["ncmoe"], win["kv"], win["heap_percent"], threads=few, split=split)]
        best = best_of(stage4)
        if best is not None:
            threads = int(best.get("threads") or 0)
            win = best
        notes.append(f"Threads getestet: {', '.join(str(t.get('threads') or 'Standard') for t in stage4)} "
                     f"(Kerne: {cores.get('physical') or '?'}, davon Leistungskerne: {cores.get('performance') or '–'})")

    bench_args, server_args = flags_for(win["load_mode"], win["ncmoe"], win["kv"], is_moe, lazy, threads, split)
    if lazy:
        notes.append("N-Gramm-Tabelle: nur -lm mmap mit Lazy Mode getestet (-lm none hält sie fest im Speicher)")
    return {
        "chosen": {**{k: win[k] for k in ("load_mode", "ncmoe", "kv", "heap_percent", "pp_tps", "tg_tps")},
                   "lazy": lazy, "threads": threads, **({"split": list(split)} if split else {})},
        "bench_args": bench_args,
        "server_args": server_args,
        "env": tuned_env(win["heap_percent"]),
        "objective": OBJECTIVE,
        "notes": notes,
        "trials": trials,
        "seconds": round(time.perf_counter() - t0, 1),
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "version": TUNING_VERSION,
    }


def describe(tuned: dict[str, Any] | None) -> str:
    """One line for CLI and report."""
    c = (tuned or {}).get("chosen")
    if not c:
        return (tuned or {}).get("objective") or "llama.cpp-Standard"
    lm = f"-lm {c['load_mode']}" + (" -lzm on" if c.get("lazy") else "")
    s = c.get("split")
    parts = [lm, f"-fitt {s[0]} -ub {s[1]}" if s else f"-ncmoe {c['ncmoe']}", f"KV {c.get('kv', 'f16')}"]
    if c.get("threads"):
        parts.append(f"-t {c['threads']}")
    if c.get("heap_percent"):
        parts.append(f"{HEAP_ENV}={c['heap_percent']}")
    return " · ".join(parts)


def alternatives(tuned: dict[str, Any] | None) -> list[tuple[str, str, int]]:
    """What else was measured, against the choice: (setting, slower | faster | same | failed, percent).
    Only trials that differ in one setting and saw the same prompt: others would compare apples with pears."""
    c = (tuned or {}).get("chosen") or {}
    names = {"kv": "KV {}", "load_mode": "-lm {}", "ncmoe": "-ncmoe {}"}
    out: dict[str, tuple[str, str, int]] = {}
    trials = [(x, [k for k in ("load_mode", "ncmoe", "kv", "heap_percent", "split", "threads") if (x.get(k) or 0) != (c.get(k) or 0)])
              for x in (tuned or {}).get("trials") or []]
    best = next((x["turn_s"] for x, differs in trials if not differs and x.get("turn_s")), None)
    for x, differs in trials:
        if len(differs) != 1 or differs[0] not in names:
            continue
        name = names[differs[0]].format(x[differs[0]])
        if not x.get("turn_s"):
            out[name] = (name, "failed", 0)
        elif best:
            p = round(100 * (x["turn_s"] / best - 1))
            out[name] = (name, "slower" if p > 0 else "faster" if p < 0 else "same", abs(p))
    return list(out.values())


def default_flags(model: dict) -> dict[str, Any]:
    """Without tuning: llama.cpp defaults, stated as such in the report."""
    return {"chosen": None, "bench_args": [], "server_args": [], "env": {}, "objective": "llama.cpp-Standard"}
