"""Second try: the map also knows what each piece means. A small model writes one everyday sentence per function, once per project.
Rankings: code (as "search" before), meaning, code and meaning merged, and all of it with the walk over the map.
Prompt and settings were fixed before the first run. Descriptions are cached, so a stopped run goes on where it was."""
import concurrent.futures as cf
import hashlib
import json
import math
import time

from bugmap import CASES, OUT, edges, project, rank, start, truth, walk

ASK = ("Piece of a program, file {f}, name {n}:\n```python\n{t}\n```\nIn one short sentence of everyday words: what does a user see or notice that depends on "
       "this piece, and what would look wrong if it had a mistake? No code names.")


def sha(x: str) -> str:
    return hashlib.sha1(x.encode()).hexdigest()


def main() -> None:
    projects = {}
    for fix, _, _ in CASES:
        if fix not in projects:
            nodes = project(fix + "^")
            projects[fix] = (nodes, edges(nodes))
    ask = lambda k, v: ASK.format(f=k[0][12:], n=k[1], t=v["text"][:1200])
    todo_all = {sha(ask(k, v)): ask(k, v) for nodes, _ in projects.values() for k, v in nodes.items()}
    f = OUT / "meaning.json"
    said = json.loads(f.read_text()) if f.exists() else {}
    todo = [(i, q) for i, q in todo_all.items() if i not in said]
    print(len(todo_all), "different pieces,", len(todo), "to describe", flush=True)
    if todo:
        t0 = time.time()
        s, c = start("qwen3-4b", ["-np", "8", "--jinja", "-fa", "on"], 8192)
        try:
            def one(job):
                r = c.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": job[1]}], "temperature": 0, "max_tokens": 60,
                                                         "chat_template_kwargs": {"enable_thinking": False}})
                r.raise_for_status()
                return job[0], r.json()["choices"][0]["message"]["content"].strip()
            with cf.ThreadPoolExecutor(8) as pool:
                for a in range(0, len(todo), 80):
                    if time.time() - t0 > 480:
                        print("time is up, run again to go on")
                        break
                    said.update(pool.map(one, todo[a:a + 80]))
                    f.write_text(json.dumps(said, ensure_ascii=False))
        finally:
            s.stop()
        print(f"described {len(said)} in {time.time() - t0:.0f} s", flush=True)
        if len(said) < len(todo_all):
            return
    ef = OUT / "embeddings.json"
    cache = json.loads(ef.read_text())
    s, c = start("qwen3-embedding-0.6b", ["--embedding", "--pooling", "last", "-b", "2048", "-ub", "2048"], 2048)
    try:
        def embed(texts):
            new = list({sha(x): x for x in texts if sha(x) not in cache}.items())
            for a in range(0, len(new), 16):
                r = c.post("/v1/embeddings", json={"input": [x for _, x in new[a:a + 16]]})
                r.raise_for_status()
                for (i, _), e in zip(new[a:a + 16], sorted(r.json()["data"], key=lambda e: e["index"])):
                    size = math.sqrt(sum(x * x for x in e["embedding"]))
                    cache[i] = [round(x / size, 5) for x in e["embedding"]]
            return [cache[sha(x)] for x in texts]
        places = []
        for fix, sentence, only in CASES:
            nodes, g = projects[fix]
            keys = list(nodes)
            q = embed(["Instruct: A user reports a bug in everyday words. Find the code that causes it.\nQuery: " + sentence])[0]
            order = {}
            for n, texts in (("code", [f"{k[0][12:]} {k[1]}\n{nodes[k]['text'][:1200]}" for k in keys]), ("meaning", [said[sha(ask(k, nodes[k]))] for k in keys])):
                order[n] = rank({k: sum(a * b for a, b in zip(q, v)) for k, v in zip(keys, embed(texts))})
            merge = lambda *os: fast(keys, os)
            order["merged"] = merge(order["code"], order["meaning"])
            seeds = {k: 1 / (i + 1) for i, k in enumerate(order["merged"][:10])}
            total = sum(seeds.values())
            order["all"] = merge(order["code"], order["meaning"], rank(walk(g, {k: w / total for k, w in seeds.items()}, keys)))
            t = truth(fix, nodes, only)
            places.append({n: min(o.index(k) + 1 for k in t) for n, o in order.items()})
            k = min(t, key=order["meaning"].index)
            print(fix, places[-1], "|", sentence, "|", k[1], "=", said[sha(ask(k, nodes[k]))][:170])
    finally:
        s.stop()
    ef.write_text(json.dumps(cache))
    for n in places[0]:
        print(n, {top: sum(p[n] <= top for p in places) for top in (1, 3, 5, 15, 30)}, "of", len(places))
    (OUT / "result-meaning.json").write_text(json.dumps(places))


def fast(keys, orders):
    pos = [{k: i for i, k in enumerate(o)} for o in orders]
    return rank({k: sum(1 / (10 + p[k]) for p in pos) for k in keys})


main()
