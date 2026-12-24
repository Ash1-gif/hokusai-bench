from atelier import tuning
from atelier.config import load_config

MODEL = {"name": "m", "path": "/nope", "file_size": 22 * 2**30, "is_moe": True}
LLAMA = {"bench": "llama-bench", "anv_uma": True}


def fake_bench(results):
    def run(binary, model, cfg, args, **kw):
        heap = int((kw.get("env") or {}).get("ANV_SYS_MEM_LIMIT", 0))
        lm = args[args.index("-lm") + 1]
        ncmoe = int(args[args.index("-ncmoe") + 1])
        kv = args[args.index("-ctk") + 1] if "-ctk" in args else "f16"
        val = results((lm, ncmoe, kv, heap))
        if val is None:
            raise RuntimeError("OOM")
        return [{"kind": "pp", "tps": val[0]}, {"kind": "tg", "tps": val[1]}]
    return run


def test_staged_search_prefers_higher_heap_and_q8(monkeypatch):
    def results(key):
        lm, n, kv, heap = key
        if heap == 0 and n == 0:
            return None                      # does not fit under the 75 % cap
        base = 800 if heap else 400
        pp = base / (1 + n) * (0.9 if lm == "mmap" else 1)
        return (pp, 31 * (0.99 if kv == "q8_0" else 1))
    monkeypatch.setattr(tuning, "llama_bench", fake_bench(results))
    monkeypatch.setattr(tuning.system, "mem_available_mb", lambda: 28000)
    monkeypatch.setattr(tuning.system, "mem_total_mb", lambda: 31446)
    res = tuning.tune(MODEL, load_config(), LLAMA, __import__("pathlib").Path("/tmp"), None)
    c = res["chosen"]
    assert c["ncmoe"] == 0 and c["heap_percent"] in (85, 90) and c["kv"] == "q8_0" and c["load_mode"] == "none"
    assert res["env"] == {"ANV_SYS_MEM_LIMIT": str(c["heap_percent"])}
    assert "--n-cpu-moe" in res["server_args"] and "-ctk" in res["server_args"]


def test_heap_skipped_when_ram_is_short(monkeypatch):
    monkeypatch.setattr(tuning.system, "mem_available_mb", lambda: 15000)
    monkeypatch.setattr(tuning.system, "mem_total_mb", lambda: 31446)
    heaps, notes = tuning.heap_candidates(MODEL, load_config(), LLAMA)
    assert heaps == [0] and len(notes) == 2
    assert tuning.heap_candidates(MODEL, load_config(), {"anv_uma": False})[0] == [0]


def test_thread_candidates():
    # Hybrid Intel (Core Ultra X7 358H): 16 cores, 4 performance cores, no SMT.
    assert tuning.thread_candidates({"logical": 16, "physical": 16, "performance": 4}) == [0, 4, 16]
    # Desktop with SMT: 8 cores, 16 threads.
    assert tuning.thread_candidates({"logical": 16, "physical": 8, "performance": None}) == [0, 4, 8, 16]
    # Physical cores unknown (other OS).
    assert tuning.thread_candidates({"logical": 4, "physical": None, "performance": None}) == [0, 2, 4]


def cpu_bench(seen):
    """CPU-only fake: speed peaks at 8 threads, -ncmoe must not be tried."""
    def run(binary, model, cfg, args, **kw):
        seen.append(list(args))
        n = int(args[args.index("-t") + 1]) if "-t" in args else 2   # llama.cpp default: 2
        tg = 20 - abs(8 - n)
        return [{"kind": "pp", "tps": 10.0 * tg}, {"kind": "tg", "tps": float(tg)}]
    return run


def test_cpu_only_tunes_threads(monkeypatch):
    seen = []
    monkeypatch.setattr(tuning, "llama_bench", cpu_bench(seen))
    monkeypatch.setattr(tuning.system, "cpu_cores", lambda: {"logical": 16, "physical": 8, "performance": None})
    res = tuning.tune(MODEL, load_config(), {"bench": "llama-bench", "devices": []},
                      __import__("pathlib").Path("/tmp"), None)
    assert res["chosen"]["threads"] == 8
    assert res["server_args"][res["server_args"].index("-t") + 1] == "8"
    assert "-t 8" in tuning.describe(res)
    assert all(a[a.index("-ncmoe") + 1] == "0" for a in seen)  # no offload search without a GPU
    assert any("Threads getestet" in n for n in res["notes"])


def test_gpu_without_offload_skips_thread_stage(monkeypatch):
    seen = []
    monkeypatch.setattr(tuning, "llama_bench", cpu_bench(seen))
    monkeypatch.setattr(tuning.system, "mem_available_mb", lambda: 28000)
    monkeypatch.setattr(tuning.system, "mem_total_mb", lambda: 31446)
    gpu = {"bench": "llama-bench", "devices": [{"backend": "Vulkan", "memory_total_mb": 23000}]}
    res = tuning.tune(MODEL, load_config(), gpu, __import__("pathlib").Path("/tmp"), None)
    assert res["chosen"]["threads"] == 0 and "-t" not in res["server_args"]
    assert not any("-t" in a for a in seen)


def test_old_entry_is_stale_only_where_cpu_works():
    old = {"chosen": {"load_mode": "none", "ncmoe": 0, "kv": "f16"}}
    assert tuning.stale(old, {"devices": []})
    assert not tuning.stale(old, {"devices": [{"backend": "Vulkan"}]})
    assert tuning.stale({"chosen": {"ncmoe": 2}}, {"devices": [{"backend": "Vulkan"}]})
    assert not tuning.stale({"chosen": {"ncmoe": 0, "threads": 0}}, {"devices": []})


def test_split_between_card_and_ram(monkeypatch):
    """A model too big for the card: measure margins and block sizes, store no layer numbers."""
    from atelier import models
    seen = []

    def run(binary, model, cfg, args, **kw):
        seen.append(list(args))
        margin, block = int(args[args.index("-fitt") + 1]), int(args[args.index("-ub") + 1])
        if margin == 512:
            raise RuntimeError("OOM")
        n = int(args[args.index("-t") + 1]) if "-t" in args else 2
        return [{"kind": "pp", "tps": 300.0 if block == 2048 else 120.0}, {"kind": "tg", "tps": 20.0 - abs(8 - n) - margin / 1024}]
    monkeypatch.setattr(tuning, "llama_bench", run)
    monkeypatch.setattr(models, "dedicated_vram_mb", lambda fresh=False: 12000)
    monkeypatch.setattr(tuning.system, "cpu_cores", lambda: {"logical": 16, "physical": 8, "performance": None})
    gpu = {"bench": "llama-bench", "devices": [{"backend": "CUDA", "memory_total_mb": 12288}]}
    res = tuning.tune(MODEL, load_config(), gpu, __import__("pathlib").Path("/tmp"), 12288)
    c, server = res["chosen"], res["server_args"]
    assert c["split"] == [1024, 2048] and c["threads"] == 8
    assert "-fitt 1024 -ub 2048" in tuning.describe(res)
    assert server[server.index("-ub") + 1] == "2048" and not {"--n-cpu-moe", "-ngl", "-fitc"} & set(server)
    assert all("-ncmoe" not in a and "-fitc" in a for a in seen) and len(seen) <= 11
    slower = tuning.llama_bench
    monkeypatch.setattr(tuning, "llama_bench", lambda b, m, c, args, **kw: slower(b, m, c, [x for x in args if x != "-t"], **kw) if "-t" not in args else [{"kind": "pp", "tps": 1.0}, {"kind": "tg", "tps": 1.0}])
    assert tuning.tune(MODEL, load_config(), gpu, __import__("pathlib").Path("/tmp"), 12288)["chosen"]["threads"] == 0
    assert tuning.stale({"chosen": {"ncmoe": 0}}, gpu, MODEL) and not tuning.stale(res, gpu, MODEL)
    assert not tuning.stale({"chosen": {"ncmoe": 0}}, gpu, {**MODEL, "file_size": 2 * 2**30})


def test_llama_bench_keeps_the_layers_it_is_told(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from atelier import models, speed
    seen = []
    monkeypatch.setattr(speed.subprocess, "run", lambda cmd, **k: seen.append(cmd) or SimpleNamespace(returncode=0, stdout=b"[]"))
    monkeypatch.setattr(models, "dedicated_vram_mb", lambda fresh=False: 12000)

    def cmd(*args, **k):
        speed.llama_bench("b", MODEL, load_config(), list(args), 8, 8, [0], 1, tmp_path / "l", **k)
        return seen[-1]
    assert (c := cmd(ngl=7))[c.index("-ngl") + 1] == "7" and "-fitt" not in c
    assert "-nopo" in cmd(ngl=7, op_offload=False) and "-fitt" in cmd(op_offload=False)
    assert cmd("-fitt", "512").count("-fitt") == 1
