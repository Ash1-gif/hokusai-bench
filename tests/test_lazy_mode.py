"""Models with an n-gram table (Qwen4): the table must stay file-backed (mmap + lazy mode).

`-lm none` read the 10.7 GiB table into memory the kernel cannot free; the auto-tuning had chosen
it from a short llama-bench run and the server was then killed for lack of memory.
"""

import os
from pathlib import Path

from atelier import models, server, tuning
from atelier.config import DEFAULTS, load_config
from atelier.runner import ram_need_mb

TABLE = 11_520_000_000  # per_layer_token_embd of Qwen4-35B-A3B (IQ4_NL, same in every UD quant)
QWEN4 = {"name": "qwen4", "path": "/nope/q.gguf", "file_size": 27_681_796_384, "cpu_tensor_bytes": TABLE,
         "is_moe": True}
PLAIN = {"name": "plain", "path": "/nope/p.gguf", "file_size": 22 * 2**30, "is_moe": True}


def load_mode_values(args: list[str]) -> list[str]:
    return [args[i + 1] for i, a in enumerate(args) if a in ("-lm", "--load-mode")]


def test_cpu_tensor_args_force_mmap_and_lazy_mode():
    assert models.cpu_tensor_args(QWEN4) == ["-ot", "per_layer_token_embd=CPU", "-lm", "mmap", "-lzm", "on"]
    assert models.cpu_tensor_args(PLAIN) == []


def test_lazy_safe_strips_pinning_flags_only_for_table_models():
    args = ["-lm", "none", "--n-cpu-moe", "0", "--load-mode=mlock", "--no-mmap", "--mlock",
            "-lzm", "off", "-ctk", "q8_0"]
    assert models.lazy_safe(QWEN4, args) == ["--n-cpu-moe", "0", "-ctk", "q8_0"]
    assert models.lazy_safe(PLAIN, args) == args


def test_server_never_combines_table_with_lm_none():
    """Old tuning entry (-lm none) plus config overrides: the table still loads lazily."""
    cfg = load_config()
    cfg.setdefault("models", {})["qwen4"] = {"server_args": ["--no-mmap"]}
    cfg["server"]["extra_args"] = ["-lm", "none"]
    tuned = {"server_args": ["-lm", "none", "--n-cpu-moe", "0"]}
    args = server.server_args(QWEN4, cfg, tuned, 8192, vision=False)
    assert load_mode_values(args) == ["mmap"]
    assert args[args.index("-lzm") + 1] == "on"
    assert "--no-mmap" not in args and "--mlock" not in args
    assert "--n-cpu-moe" in args
    # Without a table, a tuned -lm none stays (it can double prompt speed there).
    plain = server.server_args(PLAIN, load_config(), tuned, 8192, vision=False)
    assert load_mode_values(plain) == ["none"]


def test_llama_bench_never_combines_table_with_lm_none(monkeypatch, tmp_path):
    seen = {}

    class Done:
        returncode = 0
        stdout = b"[]"

    def run(cmd, **kw):
        seen["cmd"] = cmd
        return Done()

    monkeypatch.setattr("atelier.speed.subprocess.run", run)
    from atelier import speed
    speed.llama_bench("llama-bench", QWEN4, load_config(), ["-lm", "none", "-ncmoe", "0"], 512, 16, [0], 1,
                      tmp_path / "b.log")
    assert load_mode_values(seen["cmd"]) == ["mmap"] and "-lzm" in seen["cmd"]


def test_tuning_only_tries_mmap_for_table_models(monkeypatch):
    calls = []

    def bench(binary, model, cfg, args, **kw):
        calls.append(list(args))
        return [{"kind": "pp", "tps": 700.0}, {"kind": "tg", "tps": 30.0}]

    monkeypatch.setattr(tuning, "llama_bench", bench)
    monkeypatch.setattr(tuning.system, "mem_available_mb", lambda: 24000)
    monkeypatch.setattr(tuning.system, "mem_total_mb", lambda: 31446)
    res = tuning.tune(QWEN4, load_config(), {"bench": "llama-bench", "anv_uma": True}, Path("/tmp"), None)
    assert all("none" not in load_mode_values(a) for a in calls)
    assert all(t["load_mode"] == "mmap" for t in res["trials"])
    assert res["chosen"]["lazy"] is True
    assert "-lm" not in res["server_args"] and "-lm" not in res["bench_args"]
    assert "-lzm on" in tuning.describe(res)


def test_old_tuning_entries_are_not_reused():
    assert tuning.TUNING_VERSION >= 3  # v2 entries chose -lm none for Qwen4
    assert tuning.model_key(QWEN4, {"commit": "abc"}, "dev").startswith(f"v{tuning.TUNING_VERSION}|")


def test_heap_check_counts_only_gpu_part(monkeypatch):
    monkeypatch.setattr(tuning.system, "mem_available_mb", lambda: 24000)
    monkeypatch.setattr(tuning.system, "mem_total_mb", lambda: 31446)
    heaps, _ = tuning.heap_candidates(QWEN4, load_config(), {"anv_uma": True})
    assert heaps == [0]  # 16 GB on the GPU fit under the 75 % driver default


def test_fit_counts_page_cache_reserve_instead_of_table():
    """Test laptop: 30.7 GB RAM, unified memory. Sizes from the Unsloth Qwen4 quant table."""
    def level(file_size):
        return models.fit(file_size, DEFAULTS, total_mb=31446, unified=True,
                          cpu_tensor_bytes=TABLE)["level"]
    assert level(25_540_333_856) == "ok"        # UD-IQ2_S, 14.0 GB on the GPU
    assert level(27_681_796_384) == "ok"        # UD-Q2_K_XL, 16.2 GB
    assert level(32_000_000_000) == "ok"        # UD-IQ4_XS, 20.5 GB: tight but fits
    assert level(35_200_000_000) == "too_big"   # UD-Q4_K_M, 23.7 GB: no room for the page cache
    # Without the table size the whole file counts, as before.
    assert models.fit(27_681_796_384, DEFAULTS, total_mb=31446, unified=True)["level"] == "too_big"


def test_page_cache_reserve_only_for_table_on_unified_memory():
    assert models.page_cache_reserve_mb(0, DEFAULTS, True) == 0
    assert models.page_cache_reserve_mb(TABLE, DEFAULTS, False) == 0
    assert models.page_cache_reserve_mb(TABLE, DEFAULTS, True) == 3072
    cfg = load_config()
    cfg["tuning"]["page_cache_reserve_mb"] = 5000  # configurable
    assert models.fit(27_681_796_384, cfg, total_mb=31446, unified=True,
                      cpu_tensor_bytes=TABLE)["page_cache_mb"] == 5000
    assert models.fit(27_681_796_384, cfg, total_mb=31446, unified=False,
                      cpu_tensor_bytes=TABLE)["page_cache_mb"] == 0


def test_ram_check_before_loading_uses_gpu_part_and_reserve(monkeypatch):
    monkeypatch.setattr(models, "pc_memory", lambda: {"unified": True})
    cfg = load_config()
    need = ram_need_mb(QWEN4, False, cfg)
    gpu = (QWEN4["file_size"] - TABLE) / 2**20 * 1.05
    assert abs(need - (gpu + 3072 + cfg["server"]["overhead_mb"] + cfg["tuning"]["ram_reserve_mb"])) < 1
    assert need < 24000  # the 24 GB usually free on the test laptop


def test_major_faults():
    if os.path.exists(f"/proc/{os.getpid()}/stat"):
        assert isinstance(server.major_faults(os.getpid()), int)
    assert server.major_faults(2**31 - 1) is None
