"""The whole way: complaint to tested repair, with Lens. Same cases and the same final check as agent.py. solve.py <folder> <model> <even|odd> [limit]"""
import json
import shutil
import time

import box
import lens
import models
from find import HALF, LIMIT, NAME, OUT, bug_dir

right = {k: v["output"] for k, v in json.loads((OUT / "right.json").read_text()).items()}
cases = [b for b in json.loads((OUT / "cases.json").read_text()) if b["id"] % 2 == (HALF == "odd")][:LIMIT]
f_out = OUT / f"lens-{NAME}-{HALF}.json"
rows = json.loads(f_out.read_text()) if f_out.exists() else {}
with models.serve(NAME, 16384, OUT) as m:
    for b in cases:
        if str(b["id"]) in rows:
            continue
        d, t0 = bug_dir(b), time.time()
        before = box.world(d, "all")
        got = lens.repair(m, lens.Project(d, b["about"], b["input"]), b["thing"], b["sentence"], before, OUT / f"w/solve{b['id']}-{NAME}")
        hit = lambda f: f["file"] == b["file"] and f["span"][0] <= b["line"] <= f["span"][1]
        tried = got["tried"]
        r = {"seconds": round(time.time() - t0), "place": next((i + 1 for i, f in enumerate(got["suspects"]) if hit(f)), 99), "proposed": got["proposed"], "tried": len(tried),
             "thing": bool(tried) and tried[0]["now"] == right[b["thing"]], "all": bool(tried) and tried[0]["all"] == right,
             "one of them right": any(x["all"] == right for x in tried), "right was": next((i + 1 for i, x in enumerate(tried) if x["all"] == right), None), "chosen": f"{tried[0]['name']}: {tried[0]['old']}  =>  {tried[0]['new']}"[:160] if tried else "", "changed": bool(tried)}
        with open(OUT / f"tried-{NAME}-{HALF}.jsonl", "a") as f:  # to try other ways of choosing without asking for repairs again
            f.write(json.dumps({"id": b["id"], "before": before[b["thing"]], "tried": [{**{k: x[k] for k in ("file", "name", "line", "old", "new", "now", "others", "good")}, "right": x["all"] == right} for x in tried]}, ensure_ascii=False) + "\n")
        shutil.rmtree(d)
        rows[str(b["id"])] = r
        f_out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
        print(b["id"], b["name"], r, flush=True)
n = len(rows)
print(NAME, HALF, "repaired completely:", sum(r["all"] for r in rows.values()), "thing right:", sum(r["thing"] for r in rows.values()), "a right repair among the tried:", sum(r["one of them right"] for r in rows.values()),
      "function in first 5:", sum(r["place"] <= 5 for r in rows.values()), "of", n, "| seconds per case:", round(sum(r["seconds"] for r in rows.values()) / n))
