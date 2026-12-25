"""Cheap signals that need no thinking model, on the functions that took part. signals.py <folder> <model for the file name> <even|odd>

  rare      functions that few other things use come first (the user did not complain about those other things)
  sounds    a 0.6B embedding model compares the complaint with the function's code
  sounds+   the same, with the real values of this run
"""
import concurrent.futures as cf
import json
import math
from pathlib import Path

import box
import lens
import models
from find import HALF, LIMIT, OUT, bug_dir
from atelier import server
import httpx

cases = [b for b in json.loads((OUT / "cases.json").read_text()) if b["id"] % 2 == (HALF == "odd")][:LIMIT]
right = json.loads((OUT / "right.json").read_text())
base = box.copy(OUT / "w/base")
f_use = OUT / "used.json"
if f_use.exists():
    used = json.loads(f_use.read_text())
else:
    with cf.ThreadPoolExecutor(6) as pool:
        used = {k: sorted({f"{c['file']}:{c['name']}" for c in t["calls"]}) for k, t in zip(right, pool.map(lambda k: box.world(base, "trace", k), right))}
    f_use.write_text(json.dumps(used))
many: dict = {}
for fs in used.values():
    for f in fs:
        many[f] = many.get(f, 0) + 1

path = next((Path.home() / "llm-bench/models/qwen3-embedding-0.6b").glob("*.gguf"))
binary = next((Path.home() / ".local/share/atelier/llama.cpp").glob("*/*/llama-server"))
s = server.LlamaServer(str(binary), ["-m", str(path), "-ngl", "99", "-c", "4096", "-np", "1", "--embedding", "--pooling", "last", "-b", "4096", "-ub", "4096"], OUT / "embed.log")
s.start()
c = httpx.Client(base_url=s.base_url, headers={"Authorization": "Bearer " + s.api_key}, timeout=60)


def embed(texts):
    out = []
    for a in range(0, len(texts), 8):
        r = c.post("/v1/embeddings", json={"input": [t[:5000] for t in texts[a:a + 8]]})
        r.raise_for_status()
        for e in sorted(r.json()["data"], key=lambda e: e["index"]):
            n = math.sqrt(sum(x * x for x in e["embedding"]))
            out.append([x / n for x in e["embedding"]])
    return out


places: dict = {}
raw: dict = {}
try:
    for b in cases:
        p = lens.Project(bug_dir(b), b["about"], b["input"])
        now, fs = lens.record(p, b["thing"])
        hit = lambda f: f["file"] == b["file"] and f["span"][0] <= b["line"] <= f["span"][1]
        q = embed(["Instruct: A user reports a bug in everyday words. Find the code that causes it.\nQuery: " + b["sentence"]])[0]
        dot = lambda v: sum(x * y for x, y in zip(q, v))
        score = {"order it ran": [-i for i in range(len(fs))], "rare": [-many.get(f"{f['file']}:{f['name']}", 0) for f in fs],
                 "sounds": [dot(v) for v in embed([f"{f['name']}\n{lens.view(p, f, False)}" for f in fs])],
                 "sounds+": [dot(v) for v in embed([f"{f['name']}\n{lens.view(p, f, True)}\n{lens.samples(f)}" for f in fs])]}
        rank = {n: {i: r for r, i in enumerate(sorted(range(len(fs)), key=lambda i: -v[i]))} for n, v in score.items()}
        rank["rare and sounds"] = {i: rank["rare"][i] + rank["sounds"][i] for i in range(len(fs))}
        row = {n: next((k + 1 for k, i in enumerate(sorted(r, key=lambda i: r[i])) if hit(fs[i])), 99) for n, r in rank.items()}
        raw[b["id"]] = {"hit": [hit(f) for f in fs], **score}
        (OUT / f"signals-{HALF}.json").write_text(json.dumps(raw))
        for n, x in row.items():
            places.setdefault(n, []).append(x)
        print(b["id"], b["name"], len(fs), row, flush=True)
finally:
    s.stop()
for n, ps in places.items():
    print(f"{n:16}", {t: sum(x <= t for x in ps) for t in (1, 3, 5, 10, 15)}, "of", len(ps))
