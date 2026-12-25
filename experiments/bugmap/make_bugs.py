"""Builds bugs nobody picked by hand: one small change in a function that really runs, kept only if a stored thing changes without a crash.
At most one bug per function. The seed is fixed. Writes bugs.json (no sentences yet)."""
import ast
import collections
import concurrent.futures as cf
import json
import random
import shutil
import sys
from pathlib import Path

import box
from make import put

OUT, WANT = Path(sys.argv[1]), int(sys.argv[2])
SWAP = {ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">", ast.Eq: "!=", ast.NotEq: "==", ast.Add: "-", ast.Sub: "+", ast.Mult: "/", ast.Div: "*", ast.FloorDiv: "/",
        ast.And: "or", ast.Or: "and", ast.In: "not in", ast.NotIn: "in"}
SIGN = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//",
        ast.And: "and", ast.Or: "or", ast.In: "in", ast.NotIn: "not in"}


def changes(src: str, fn: ast.AST):
    """(line, column, old text, new text, kind) for every small mistake a person could make here."""
    lines = src.split("\n")
    found = []

    def between(a, b, op):  # the operator between two parts on one line
        if a.end_lineno != b.lineno:
            return
        raw = lines[b.lineno - 1].encode()
        gap = raw[a.end_col_offset:b.col_offset].decode()
        old = SIGN.get(type(op))
        if old and gap.count(old) == 1 and gap.strip(" ()") == old:
            at = a.end_col_offset + len(gap[:gap.index(old)].encode())
            found.append((b.lineno, at, old, SWAP[type(op)], "operator"))
    for n in ast.walk(fn):
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            between(n.left, n.comparators[0], n.ops[0])
        elif isinstance(n, ast.BinOp):
            between(n.left, n.right, n.op)
        elif isinstance(n, ast.BoolOp):
            for a, b in zip(n.values, n.values[1:]):
                between(a, b, n.op)
        elif isinstance(n, ast.Constant) and type(n.value) in (int, float) and n.lineno == n.end_lineno:
            old = lines[n.lineno - 1].encode()[n.col_offset:n.end_col_offset].decode()
            new = {0: "1", 1: "2"}.get(n.value, repr(n.value + 1) if isinstance(n.value, int) else repr(round(n.value * 2, 4)))
            found.append((n.lineno, n.col_offset, old, new, "number"))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("min", "max", "any", "all"):
            new = {"min": "max", "max": "min", "any": "all", "all": "any"}[n.func.id]
            found.append((n.func.lineno, n.func.col_offset, n.func.id, new, "function"))
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not) and n.lineno == n.operand.lineno:
            old = lines[n.lineno - 1].encode()[n.col_offset:n.operand.col_offset].decode()
            found.append((n.lineno, n.col_offset, old, "", "negation"))
        elif isinstance(n, (ast.AugAssign, ast.Expr)) and n.lineno == n.end_lineno and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)):
            old = lines[n.lineno - 1].encode()[n.col_offset:n.end_col_offset].decode()
            found.append((n.lineno, n.col_offset, old, "pass", "forgotten step"))
    return found


def main() -> None:
    base = box.copy(OUT / "w/base")
    right = box.world(base, "all", "--about")
    (OUT / "right.json").write_text(json.dumps(right, ensure_ascii=False))
    ran = collections.Counter()
    with cf.ThreadPoolExecutor(8) as pool:
        for t in pool.map(lambda k: box.world(base, "trace", k), right):
            for f in {(c["file"], c["name"]) for c in t["calls"]}:
                ran[f] += 1
    print(len(right), "things,", len(ran), "different functions take part")
    rnd = random.Random(20261223)
    todo = []
    for (file, name) in sorted(ran):
        if file.startswith("tasks") or "." in name and name.split(".")[0][0].islower() and False:
            continue
        src = (base / "src/atelier" / file).read_text()
        fn = None
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.FunctionDef) and n.name == name.split(".")[-1]:
                fn = n
                break
        got = changes(src, fn) if fn else []
        rnd.shuffle(got)
        if got:
            todo.append((file, name, got[:6]))
    rnd.shuffle(todo)

    def attempt(job):
        i, (file, name, got) = job
        for c in got:
            d = box.copy(OUT / f"w/try{i}")
            if not put(d / "src/atelier" / file, *c[:4]):
                continue
            r = box.world(d, "all")
            shutil.rmtree(d)
            if not r or "error" in r:
                continue
            diff = [k for k in right if r[k] != right[k]["output"]]
            if diff and not any("Absturz" in r[k] for k in diff):
                return {"file": file, "name": name, "line": c[0], "col": c[1], "old": c[2], "new": c[3], "kind": c[4], "changed": diff,
                        "thing": diff[0] if len(diff) < 3 else random.Random(name).choice(diff)}
        return None
    with cf.ThreadPoolExecutor(8) as pool:
        bugs = [b for b in pool.map(attempt, enumerate(todo)) if b][:WANT]
    for i, b in enumerate(bugs):
        d = box.copy(OUT / f"w/bug{i}")
        put(d / "src/atelier" / b["file"], b["line"], b["col"], b["old"], b["new"])
        r = box.world(d, "all")
        b.update(id=i, about=right[b["thing"]]["about"], input=right[b["thing"]]["input"], wrong=r[b["thing"]], right=right[b["thing"]]["output"])
        shutil.rmtree(d)
        print(i, b["file"], b["name"], b["line"], repr(b["old"]), "to", repr(b["new"]), "|", len(b["changed"]), "things changed, shown:", b["thing"])
    (OUT / "bugs.json").write_text(json.dumps(bugs, ensure_ascii=False, indent=1))
    print(len(bugs), "bugs of", len(todo), "functions tried", dict(collections.Counter(b["kind"] for b in bugs)))


main()
