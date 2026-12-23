"""Real history, no model: a thing looks different after real work on the code. Does trying out the changes name the cause?

For pairs of versions of this repository: make all stored things with the old and the new code. For each thing that differs, delta debugging
finds the smallest set of line changes. Then the check: only these changes on the old code must give exactly the new look."""
import concurrent.futures as cf
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lens"))
from engine import apply, changes, smallest  # noqa: E402

OUT = Path(sys.argv[1])
PAIRS = [p.split("..") for p in sys.argv[2:]]


def git(*a: str) -> bytes:
    return subprocess.run(["git", *a], capture_output=True, check=True, cwd=box.REPO).stdout


def code_at(rev: str) -> dict[str, bytes]:
    names = git("ls-tree", "-r", "--name-only", rev, "src/atelier").decode().split("\n")
    return {n: git("show", f"{rev}:{n}") for n in names if n.endswith((".py", ".toml"))}


def make(code: dict, tag: str, *what: str) -> dict:
    d = box.copy(OUT / f"w/{tag}")  # tests stay today's, they only provide the things
    try:
        for p, data in code.items():
            (d / p).parent.mkdir(parents=True, exist_ok=True)
            (d / p).write_bytes(data)
        return box.world(d, *what) or {"error": "no result"}
    finally:
        shutil.rmtree(d)


for old_rev, new_rev in PAIRS:
    t0 = time.time()
    old, new = code_at(old_rev), code_at(new_rev)
    old = {p: x for p, x in old.items() if p.endswith(".py")}
    tasks = {p: x for p, x in new.items() if p.endswith(".toml")}  # same tasks on both sides, only the program differs
    new = {p: x for p, x in new.items() if p.endswith(".py")}
    a, b = make({**old, **tasks}, "a", "all"), make({**new, **tasks}, "b", "all")
    if "error" in a or "error" in b:
        print(old_rev, new_rev, "cannot be compared:", (a.get("error") or b.get("error"))[-160:].replace("\n", " "))
        continue
    differ = [k for k in a if a[k] != b.get(k)]
    parts = changes(old, new)
    print(f"\n{old_rev}..{new_rev}: {len(parts)} places changed in {len({c['file'] for c in parts})} files, {len(differ)} of {len(a)} things look different")

    def cause(k):
        n = [0]

        def differs(some):
            n[0] += 1
            r = make({**apply(old, some), **tasks}, f"d{abs(hash(k)) % 10**6}-{n[0]}", "all")
            return "error" not in r and r.get(k) == b[k]
        t = time.time()
        return k, smallest(parts, differs), n[0], time.time() - t
    with cf.ThreadPoolExecutor(6) as pool:
        for k, got, n, s in pool.map(cause, differ[:12]):
            print(f"  {k}: {str(a[k])[:90]} -> {str(b[k])[:90]}\n     {len(got)} of {len(parts)} changes, {n} tries, {s:.0f} s:", "; ".join(f"{c['file'][12:]} {c['name']}" for c in got)[:300])
    print(f"  {time.time() - t0:.0f} s")
