"""Can plain code plus tiny models narrow a bug down from one everyday sentence?

For each past fix we take the code BEFORE the fix. Truth: the functions the fix changed. Three rankings of all functions:
  search  a 0.6B embedding model compares the sentence with each function
  map     starts at the ten best search hits and walks over the project map (calls and data flow)
  both    the two rankings merged
Then a small chat model reads the first 15 of "search" and of "both", one at a time, and says how likely each is the cause.
Settings were fixed before the first run. Models never run at the same time.
"""
import ast
import collections
import hashlib
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

from atelier import server
from atelier.config import load_config
from atelier.detect import gguf

HERE = Path(__file__).parent
OUT = Path(sys.argv[1])
JUDGE = sys.argv[2] if len(sys.argv) > 2 else "qwen3-4b"
CASES = [  # fix, sentence, only these changed functions count (None: all)
    ("a105cf0", "Beim Logo fehlt das N, der Schriftzug ist links abgeschnitten.", None),
    ("45784e0", "Im Ergebnis steht nicht, warum ein Modell Aufgaben ausgelassen hat.", None),
    ("d6d6be5", "Das Modell antwortet 15,66 und meint zwei Zahlen, bekommt aber null Punkte.", {"numbers"}),
    ("d6d6be5", "Ein Modell hat gar nichts geantwortet und trotzdem Punkte bekommen.", {"instructions"}),
    ("d6d6be5", "Das Modell schreibt erst einen Satz und dann richtiges JSON, es wird aber als falsch gewertet.", {"extract_json"}),
    ("0b04ec6", "Die vier Stühle am Tisch stecken alle ineinander.", None),
    ("080e034", "Die Tischplatte liegt auf dem Boden zwischen den Beinen.", None),
    ("2ffb090", "Beim Auto stecken Vorderrad und Hinterrad an derselben Stelle.", None),
    ("1e057b0", "Qwen4 gibt nur Fehler 500, wenn das Denken ausgeschaltet ist.", None),
    ("b69f13e", "Das Tempo ohne Grafikkarte ist viel zu hoch, das kann die CPU gar nicht.", None),
    ("a4e5791", "Bei großen Monstern sagt die Bewertung, dass Augen fehlen, obwohl beide da sind.", None),
    ("94c0364", "Das Monster soll weiße Federn haben, wird aber blau gemalt.", None),
    ("39bc4d8", "Der Schneemann ist im Bild winzig.", None),
    ("a343b2c", "Er sagt, der Arbeitsspeicher ist voll, obwohl noch 8 GB frei sind.", None),
    ("5da0491", "Die App ist auf Englisch, der Bericht geht aber auf Deutsch auf.", None),
    ("ab10734", "Ein leerer Rahmen ohne Monster bekommt 100 Punkte.", None),
]


def git(*a: str) -> str:
    return subprocess.run(["git", *a], capture_output=True, text=True, check=True).stdout


def project(rev: str) -> dict:
    """Nodes: functions, methods, and module constants of 3 lines or more. Key: (file, name)."""
    nodes = {}
    for f in git("ls-tree", "-r", "--name-only", rev, "src/atelier").split():
        if not f.endswith(".py") or f.endswith("i18n.py"):
            continue
        src = git("show", f"{rev}:{f}")
        lines, tree = src.split("\n"), ast.parse(src)
        imports = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("atelier"):
                for a in n.names:
                    imports[a.asname or a.name] = (n.module, a.name)
            elif isinstance(n, ast.Import):
                for a in n.names:
                    if a.name.startswith("atelier"):
                        imports[a.asname or a.name] = (a.name, None)

        def add(name, n, cls=None):
            first = min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", [])])
            nodes[(f, name)] = {"n": n, "a": first, "z": n.end_lineno, "cls": cls, "imports": imports,
                                "text": "\n".join(lines[first - 1:n.end_lineno])}
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                add(n.name, n)
            elif isinstance(n, ast.ClassDef):
                for m in n.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        add(f"{n.name}.{m.name}", m, n.name)
            elif isinstance(n, (ast.Assign, ast.AnnAssign)) and n.end_lineno - n.lineno >= 2:
                t = n.targets[0] if isinstance(n, ast.Assign) else n.target
                if isinstance(t, ast.Name):
                    add(t.id, n)
    return nodes


def edges(nodes: dict) -> dict:
    """Who is connected with whom, and how strongly. Calls and used constants count 1, shared data 1 / (writers x readers)."""
    g = collections.defaultdict(lambda: collections.defaultdict(float))
    short = collections.defaultdict(list)
    for k in nodes:
        short[k[1].split(".")[-1]].append(k)
    writers, readers = collections.defaultdict(set), collections.defaultdict(set)

    def module_file(mod, name):
        base = "src/" + mod.replace(".", "/")
        return [(p, name) for p in (base + ".py", base + "/__init__.py")]

    for k, v in nodes.items():
        def link(o):
            if o in nodes and o != k:
                g[k][o] += 1
                g[o][k] += 1
                return True
            return False
        for n in ast.walk(v["n"]):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                if not link((k[0], n.id)) and n.id in v["imports"] and v["imports"][n.id][1]:
                    any(link(o) for o in module_file(v["imports"][n.id][0], n.id))
            elif isinstance(n, ast.Attribute):
                owner = n.value.id if isinstance(n.value, ast.Name) else None
                if owner == "self" and link((k[0], f"{v['cls']}.{n.attr}")):
                    continue
                if owner in v["imports"]:
                    mod, name = v["imports"][owner]
                    if any(link(o) for o in module_file(f"{mod}.{name}" if name else mod, n.attr)):
                        continue
                if isinstance(n.ctx, ast.Store):
                    writers[n.attr].add(k)
                elif len(short[n.attr]) == 1 and "." in short[n.attr][0][1]:
                    link(short[n.attr][0])
                else:
                    readers[n.attr].add(k)
            elif isinstance(n, ast.keyword) and n.arg:
                writers[n.arg].add(k)
            elif isinstance(n, ast.Dict):
                for key in n.keys:
                    if isinstance(key, ast.Constant) and isinstance(key.value, str):
                        writers[key.value].add(k)
            elif isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
                (writers if isinstance(n.ctx, ast.Store) else readers)[n.slice.value].add(k)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args \
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                readers[n.args[0].value].add(k)
    for key, ws in writers.items():
        rs = readers.get(key, set())
        if rs and len(ws) * len(rs) <= 40:
            for w in ws:
                for r in rs - {w}:
                    g[w][r] += 1 / (len(ws) * len(rs))
                    g[r][w] += 1 / (len(ws) * len(rs))
    return g


def truth(fix: str, nodes: dict, only: set | None) -> set:
    hit, f = set(), None
    for line in git("show", fix, "--format=", "-U0", "--", "src/atelier/*.py").split("\n"):
        if line.startswith("--- a/"):
            f = line[6:]
        m = re.match(r"@@ -(\d+)(?:,(\d+))? ", line)
        if m:
            a, count = int(m[1]), int(m[2] or 1)
            for k, v in nodes.items():
                if k[0] == f and (v["a"] <= a < v["z"] if count == 0 else a <= v["z"] and a + count - 1 >= v["a"]):
                    hit.add(k)
    return {k for k in hit if not only or k[1] in only}


def walk(g: dict, seeds: dict, keys: list) -> dict:
    p = dict(seeds)
    for _ in range(40):
        q = {k: 0.3 * v for k, v in seeds.items()}
        for k, v in p.items():
            total = sum(g[k].values())
            if not total:
                q[k] = q.get(k, 0) + 0.7 * v
            for o, w in g[k].items():
                q[o] = q.get(o, 0) + 0.7 * v * w / total
        p = q
    return {k: p.get(k, 0.0) for k in keys}


def start(name: str, extra: list | None, ctx: int):
    path = next(p for p in (Path.home() / "llm-bench/models" / name).glob("*.gguf") if "mmproj" not in p.name)
    binary = next((Path.home() / ".local/share/atelier/llama.cpp").glob("*/*/llama-server"))
    args = ["-m", str(path), "-ngl", "99", "-c", str(ctx), "-np", "1", *extra] if extra else \
        server.server_args(gguf.inspect(path), load_config(None), None, ctx, False)
    s = server.LlamaServer(str(binary), args, OUT / f"{name}.log")
    s.start()
    return s, httpx.Client(base_url=s.base_url, headers={"Authorization": "Bearer " + s.api_key}, timeout=120)


def rank(score: dict) -> list:
    return sorted(score, key=lambda k: (-score[k], k))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cases, projects = [], {}
    for fix, sentence, only in CASES:
        if fix not in projects:
            nodes = project(fix + "^")
            projects[fix] = (nodes, edges(nodes))
        t = truth(fix, projects[fix][0], only)
        cases.append({"fix": fix, "sentence": sentence, "truth": t})
        print(fix, len(projects[fix][0]), "nodes, repaired in:", sorted(k[1] for k in t))
    if "--dry" in sys.argv:
        return
    cache_file = OUT / "embeddings.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    t0 = time.time()
    s, c = start("qwen3-embedding-0.6b", ["--embedding", "--pooling", "last", "-b", "2048", "-ub", "2048"], 2048)
    try:
        def embed(texts: list[str]) -> list:
            ids = [hashlib.sha1(x.encode()).hexdigest() for x in texts]
            todo = list({i: x for i, x in zip(ids, texts) if i not in cache}.items())
            for a in range(0, len(todo), 16):
                r = c.post("/v1/embeddings", json={"input": [x for _, x in todo[a:a + 16]]})
                r.raise_for_status()
                for (i, _), e in zip(todo[a:a + 16], sorted(r.json()["data"], key=lambda e: e["index"])):
                    v = e["embedding"]
                    size = math.sqrt(sum(x * x for x in v))
                    cache[i] = [round(x / size, 5) for x in v]
            return [cache[i] for i in ids]
        for case in cases:
            nodes, g = projects[case["fix"]]
            keys = list(nodes)
            vecs = embed([f"{k[0][12:]} {k[1]}\n{nodes[k]['text'][:1200]}" for k in keys])
            q = embed(["Instruct: A user reports a bug in everyday words. Find the code that causes it.\nQuery: " + case["sentence"]])[0]
            sim = {k: sum(a * b for a, b in zip(q, v)) for k, v in zip(keys, vecs)}
            top = rank(sim)[:10]
            weight = {k: math.exp(20 * (sim[k] - sim[top[0]])) for k in top}
            total = sum(weight.values())
            near = walk(g, {k: w / total for k, w in weight.items()}, keys)
            a, b = rank(sim), rank(near)
            pa, pb = {k: i for i, k in enumerate(a)}, {k: i for i, k in enumerate(b)}
            both = rank({k: 1 / (10 + pa[k]) + 1 / (10 + pb[k]) for k in keys})
            case["ranks"] = {"search": a, "map": b, "both": both}
    finally:
        s.stop()
    cache_file.write_text(json.dumps(cache))
    print(f"\nsearch and map: {time.time() - t0:.0f} s")
    place = lambda order, t: min((order.index(k) + 1 for k in t), default=999)
    for case in cases:
        case["place"] = {n: place(o, case["truth"]) for n, o in case["ranks"].items()}
        print(case["fix"], case["place"], case["sentence"])
    for n in ("search", "map", "both"):
        print(n, {top: sum(x["place"][n] <= top for x in cases) for top in (1, 3, 5, 15, 30)}, "of", len(cases))

    t0 = time.time()
    s, c = start(JUDGE, None, 4096)
    asked = 0
    try:
        for case in cases:
            nodes, _ = projects[case["fix"]]
            seen: dict = {}
            for k in dict.fromkeys(case["ranks"]["search"][:15] + case["ranks"]["both"][:15]):
                text, best = nodes[k]["text"], -99.0
                for a in range(0, min(len(text), 7500), 2500):
                    prompt = (f"A user reports a bug: {case['sentence']}\n\nOne piece of the program, {k[0][12:]}, {k[1]}:\n```python\n{text[a:a + 2500]}\n```\n"
                              "Could the mistake behind this report be in this piece of code? Answer with one word: yes or no.")
                    r = c.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 1,
                                                             "logprobs": True, "top_logprobs": 20, "chat_template_kwargs": {"enable_thinking": False}})
                    r.raise_for_status()
                    p = {"yes": 1e-9, "no": 1e-9}
                    for x in r.json()["choices"][0]["logprobs"]["content"][0]["top_logprobs"]:
                        w = x["token"].strip().lower()
                        if w in p:
                            p[w] += math.exp(x["logprob"])
                    best = max(best, math.log(p["yes"] / p["no"]))
                    asked += 1
                seen[k] = best
            for n in ("search", "both"):
                order = rank({k: seen[k] for k in case["ranks"][n][:15]})
                case["place"][n + "+judge"] = place(order, case["truth"] & set(order))
                case.setdefault("first", {})[n] = [k[1] for k in order[:3]]
    finally:
        s.stop()
    print(f"\n{JUDGE}: {asked} questions in {time.time() - t0:.0f} s, context 4096")
    for case in cases:
        print(case["fix"], {n: v for n, v in case["place"].items() if "judge" in n}, case["first"]["both"])
    for n in ("search+judge", "both+judge"):
        print(n, {top: sum(x["place"][n] <= top for x in cases) for top in (1, 3, 5, 15)}, "of", len(cases))
    (OUT / f"result-{JUDGE}.json").write_text(json.dumps([{"fix": x["fix"], "sentence": x["sentence"], "truth": sorted(k[1] for k in x["truth"]),
                                                           "place": x["place"], "first": x["first"]} for x in cases], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
