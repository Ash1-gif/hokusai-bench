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
