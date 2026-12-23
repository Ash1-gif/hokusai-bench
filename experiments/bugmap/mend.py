"""Only the repair step: the broken function is given. Which way of asking finds the right repair? mend.py <folder> <model> <even|odd> [limit]"""
import json
import re
import shutil
import time

import box
import lens
import models
from find import HALF, LIMIT, NAME, OUT, bug_dir

right = {k: v["output"] for k, v in json.loads((OUT / "right.json").read_text()).items()}
cases = [b for b in json.loads((OUT / "cases.json").read_text()) if b["id"] % 2 == (HALF == "odd")][:LIMIT]


def parse(p, f, r) -> list[dict]:
    a, z = f["span"]
    code, out = p.lines(f["file"]), []
    clean = lambda s: re.sub(r"\s{3}# .*$", "", s.strip().strip("`")).strip()
    for o, w in re.findall(r"OLD:[ \t]*(.+?)\n+\s*(?:\*\*)?NEW:[ \t]*(.+)", r):
        o, w = clean(o), clean(w)
        for k in [k for k in range(a, z + 1) if code[k - 1].strip() == o][:2]:
            if w and w != o:
                out.append({"file": f["file"], "name": f["name"], "line": k, "old": o, "new": w, "why": ""})
    return out


def ask(m, p, b, now, f, kind) -> list[dict]:
    start = lens.head(p, b["sentence"], now) + f"The mistake is in {f['name']}. After # you see real values from this run.\n```python\n{lens.view(p, f, True)}\n```\nReal calls:\n{lens.samples(f)}\n"
    form = "OLD: the wrong line exactly as in the code\nNEW: the corrected line"
    if kind == "one line, 3 tries":  # now part of lens.proposals
        return lens.proposals(m, p, b["sentence"], now, f, 3)
    if kind == "five ideas":
        r = m.ask(start + "Exactly one line is wrong, by a small slip: a swapped sign or comparison, a wrong number, a missing or extra not, min instead of max, a missing step. "
                  "Give the five most likely repairs, each for a different line or a different slip, most likely first. No explanations, no values after #. Form for each:\n" + form, 700)
        return parse(p, f, r)
    r = m.ask(start + "Exactly one line is wrong, by a small slip. First go through the lines that matter: say in a few words what each should do and what it really does. Then give up to three repairs, "
              "most likely first, each in this form without the values after #:\n" + form, 1100)
    return parse(p, f, r)


kinds = ("one line, 3 tries", "five ideas", "think first")
score = {k: [] for k in kinds}
spent = dict.fromkeys(kinds, 0.0)
with models.serve(NAME, 16384, OUT) as m:
    for b in cases:
        d = bug_dir(b)
        p = lens.Project(d, b["about"], b["input"])
        now, fs = lens.record(p, b["thing"])
        f = min((f for f in fs if f["file"] == b["file"] and f["span"][0] <= b["line"] <= f["span"][1]), key=lambda f: f["span"][1] - f["span"][0], default=None)
        if not f:
            continue
        before = box.world(d, "all")
        row = {}
        for k in kinds:
            t = time.time()
            fixes = ask(m, p, b, now, f, k)
            spent[k] += time.time() - t
            tried = lens.try_out(p, b["thing"], before, fixes, OUT / f"w/mend{b['id']}")
            good = any(x["all"] == right for x in tried)
            score[k].append(good)
            row[k] = f"{len(fixes)} ideas, {len(tried)} change it, {'RIGHT' if good else '-'}"
        shutil.rmtree(d)
        print(b["id"], b["name"], repr(b["new"]), "should be", repr(b["old"]), row, flush=True)
for k in kinds:
    print(f"{k:20} {sum(score[k])} of {len(score[k])}, {spent[k] / max(1, len(score[k])):.0f} s each")
