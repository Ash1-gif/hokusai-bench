"""Experiment: how often is the broken function first, with and without real values? find.py <folder> <model> <even|odd> [limit]"""
import json
import sys
import time
from pathlib import Path

import box
import lens
import models

OUT, NAME, HALF = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
LIMIT = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else 99


def bug_dir(b: dict) -> Path:
    from make import put
    d = box.copy(OUT / f"w/case{b['id']}-{NAME}")
    assert put(d / "src/atelier" / b["file"], b["line"], b["col"], b["old"], b["new"])
    return d


if __name__ == "__main__":
    cases = [b for b in json.loads((OUT / "cases.json").read_text()) if b["id"] % 2 == (HALF == "odd")][:LIMIT]
    places = {n: [] for n in ("values", "values+compare", "code only")}
    t0 = time.time()
    with models.serve(NAME, 16384, OUT) as m:
        for b in cases:
            p = lens.Project(bug_dir(b), b["about"], b["input"])
            now, fs = lens.record(p, b["thing"])
            hit = lambda f: f["file"] == b["file"] and f["span"][0] <= b["line"] <= f["span"][1]
            place = lambda o: next((i + 1 for i, f in enumerate(o) if hit(f)), 99)
            row = {}
            order = {"values": lens.suspects(m, p, b["sentence"], now, fs, True, False)}
            order["values+compare"] = lens.side_by_side(m, p, b["sentence"], now, order["values"])
            if "--plain" in sys.argv:
                order["code only"] = lens.suspects(m, p, b["sentence"], now, fs, False, False)
            for n, o in order.items():
                row[n] = place(o)
                places[n].append(row[n])
            print(b["id"], b["name"], len(fs), "took part", row, f"{time.time() - t0:.0f} s", flush=True)
        print(NAME, m.calls, "questions,", m.tokens_in, "tokens read")
    for n, ps in places.items():
        print(n, {t: sum(x <= t for x in ps) for t in (1, 2, 3, 5, 10)}, "of", len(ps))
