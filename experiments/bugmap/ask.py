"""Which way of asking helps a small model most? Same cases, same recordings. ask.py <folder> <model> <even|odd> <limit>

  close     code with real values, yes/no
  promise   no code: name, description and real calls. Did the function keep what its name promises?
  line      code with real values. Copy the wrong line, or NONE. Suspicion: how unlikely NONE is
  together  mean rank of the three
"""
import json
import math
import sys
import time
from pathlib import Path

import lens
import models
from find import HALF, LIMIT, NAME, OUT, bug_dir

KINDS = ("close", "promise", "line") if "--line" in sys.argv else ("close", "promise")
cases = [b for b in json.loads((OUT / "cases.json").read_text()) if b["id"] % 2 == (HALF == "odd")][:LIMIT]
places: dict = {}
raw: dict = {}
f_out = OUT / f"ask-{NAME}-{HALF}.json"
with models.serve(NAME, 16384, OUT) as m:
    spent: dict = {}
    for b in cases:
        p = lens.Project(bug_dir(b), b["about"], b["input"])
        now, fs = lens.record(p, b["thing"])
        h = lens.head(p, b["sentence"], now)
        hit = lambda f: f["file"] == b["file"] and f["span"][0] <= b["line"] <= f["span"][1]
        score = {k: {} for k in KINDS}
        said = {}
        for kind, i, f in [(k, i, f) for k in KINDS for i, f in enumerate(fs)]:  # one kind after the other keeps the prompt cache warm
            doc = next((x.strip().strip('"') for x in p.lines(f["file"])[f["span"][0]:f["span"][0] + 6] if x.strip().startswith('"""')), "")
            t = time.time()
            if kind == "close":
                score["close"][i] = m.choose(h + f"This function took part, {f['file']}, {f['name']}, called {f['count']} times:\n```python\n{lens.view(p, f, True)}\n```\nReal calls:\n{lens.samples(f)}\n"
                                         "Read the code closely. Does this function contain a mistake, such as a wrong sign, a wrong number, a wrong comparison or a missing step, "
                                         "that explains the complaint? Answer with one word: yes or no.", ["yes", "no"])["yes"]
                spent["close"] = spent.get("close", 0) + time.time() - t
            elif kind == "promise":
                score["promise"][i] = m.choose(f"A function of a program. Name: {f['name']}. {('Description: ' + doc) if doc else ''}\nIts first line: {next(x for x in p.lines(f['file'])[f['span'][0] - 1:] if 'def ' in x).strip()}\n"
                                           f"Real calls:\n{lens.samples(f, 6)}\nLooking only at what goes in and what comes out: is any result wrong? Answer with one word: yes or no.", ["yes", "no"])["yes"]
                spent["promise"] = spent.get("promise", 0) + time.time() - t
            else:
                c = m.chat([{"role": "user", "content": h + f"This function took part, {f['file']}, {f['name']}. After # you see real values.\n```python\n{lens.view(p, f, True)}\n```\n"
                             "If one line is wrong, copy that line without the values. If all lines are right, answer NONE."}], 40, logprobs=True, top_logprobs=20)
                first = c["logprobs"]["content"][0]["top_logprobs"]
                score["line"][i] = 1 - sum(math.exp(x["logprob"]) for x in first if x["token"].strip().upper().startswith(("NON", "NONE", "NO")))
                said[i] = c["message"]["content"][:100]
                spent["line"] = spent.get("line", 0) + time.time() - t
        ranks = {n: {i: r for r, i in enumerate(sorted(s, key=lambda i: -s[i]))} for n, s in score.items()}
        ranks["together"] = {i: sum(ranks[n][i] for n in score) for i in score["close"]}
        raw[b["id"]] = {"hit": [hit(f) for f in fs], **{k: [v[i] for i in range(len(fs))] for k, v in score.items()}}
        (OUT / f"asked-{NAME}-{HALF}.json").write_text(json.dumps(raw))
        row = {}
        for n, r in ranks.items():
            order = sorted(r, key=lambda i: r[i])
            row[n] = next((k + 1 for k, i in enumerate(order) if hit(fs[i])), 99)
            places.setdefault(n, []).append(row[n])
        true_line = p.lines(b["file"])[b["line"] - 1].strip()
        right_line = any(hit(fs[i]) and s.strip().strip("`")[:50] in true_line for i, s in said.items() if s.strip())
        places.setdefault("wrong line named", []).append(1 if right_line else 99)
        print(b["id"], b["name"], len(fs), row, "line named" if right_line else "", flush=True)
        f_out.write_text(json.dumps(places))
    print(NAME, {k: f"{v:.0f} s" for k, v in spent.items()})
for n, ps in places.items():
    print(f"{n:18}", {t: sum(x <= t for x in ps) for t in (1, 2, 3, 5, 10)}, "of", len(ps))
