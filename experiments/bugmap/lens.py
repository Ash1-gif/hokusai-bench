"""From a complaint about one thing back to the cause, and to a tested repair.

The project map here is made of real things, not only of code:
  thing (a grade, a picture)  --made by-->  calls with their real values  --of-->  functions  --in-->  files
Steps:
  1. make the thing again and record every call (no model)
  2. a small model looks at each function that took part, with real values, and says how suspicious it is
  3. it compares the most suspicious ones side by side
  4. it writes small repairs; each is tried out: does the thing change, does anything break? (no model)
  5. it chooses between the results, looking only at the complaint and what comes out now
"""
import ast
import concurrent.futures as cf
import difflib
import re
import shutil
from pathlib import Path

import box

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def text(v: dict, n: int = 1500) -> str:
    return "\n".join(f"{k}: " + ("\n" + "\n".join(x) if isinstance(x, list) else str(x)) for k, x in v.items())[:n]


class Project:
    def __init__(self, folder: Path, about: str, given: str):
        self.dir, self.about, self.given = folder, about, given
        self.src = {}

    def lines(self, file: str) -> list[str]:
        if file not in self.src:
            self.src[file] = (self.dir / "src/atelier" / file).read_text().split("\n")
        return self.src[file]

    def span(self, file: str, first: int) -> tuple[int, int]:
        for n in ast.walk(ast.parse("\n".join(self.lines(file)))):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and min([n.lineno] + [d.lineno for d in n.decorator_list]) == first:
                return first, n.end_lineno
        return first, first


def record(p: Project, thing: str) -> tuple[dict, list[dict]]:
    """Step 1. Functions in the order they first ran, each with sample calls."""
    t = box.world(p.dir, "trace", thing)
    fs: dict = {}
    for c in t["calls"]:
        f = fs.setdefault((c["file"], c["line"]), {"file": c["file"], "name": c["name"], "line": c["line"], "calls": [], "count": 0})
        f["count"] += 1
        if len(f["calls"]) < 12 and (c["in"], c["out"]) not in [(x["in"], x["out"]) for x in f["calls"]]:
            f["calls"].append(c)
    for f in fs.values():
        f["span"] = p.span(f["file"], f["line"])
    return t["output"], list(fs.values())


def samples(f: dict, n: int = 3) -> str:
    return "\n".join(f"  ({', '.join(f'{a}={b}' for a, b in c['in'].items())}) returned {c['out']}"[:420] for c in f["calls"][:n])


def view(p: Project, f: dict, values: bool, limit: int = 70) -> str:
    """The code of a function. With values: only what ran, and what each line set, from the first recorded call."""
    a, z = f["span"]
    code = p.lines(f["file"])
    inner = [g for g in range(a, z + 1)]
    notes, ran = {}, set()
    if values:
        for c in f["calls"][:3]:
            for line, diff in c.get("lines", []):
                ran.add(line)
                if diff and line != a:
                    notes.setdefault(line, [])
                    s = ", ".join(f"{k}={v[:70]}" for k, v in list(diff.items())[:3])
                    if len(notes[line]) < 2 and s not in notes[line]:
                        notes[line].append(s)
    if z - a > limit and ran:  # long: keep what ran and one line around
        inner = [g for g in inner if any(h in ran for h in (g - 1, g, g + 1)) or g < a + 2][:limit * 2]
    out, last = [], a - 1
    for g in inner:
        if g != last + 1:
            out.append("    ...")
        out.append(code[g - 1] + (f"   # {' | '.join(notes[g])}" if g in notes else ""))
        last = g
    return "\n".join(out)[:7000]


def head(p: Project, complaint: str, now: dict) -> str:
    return (f"A user complains about a program: \"{complaint}\"\nThe thing: {p.about}\nIts input: {p.given[:500]}\nWhat the program made of it now:\n{text(now, 900)}\n\n")


def suspects(m, p: Project, complaint: str, now: dict, fs: list[dict], values: bool = True, compare: bool = False) -> list[dict]:
    """Steps 2 and 3. All functions, most suspicious first."""
    for f in fs:
        q = (head(p, complaint, now) + f"This function took part, {f['file']}, {f['name']}, called {f['count']} times:\n```python\n{view(p, f, values)}\n```\n"
             + (f"Real calls:\n{samples(f)}\n" if values else "")
             + "Read the code closely. Does this function contain a mistake, such as a wrong sign, a wrong number, a wrong comparison or a missing step, that explains the complaint? "
               "Answer with one word: yes or no.")
        f["yes"] = m.choose(q, ["yes", "no"])["yes"]
    fs = sorted(fs, key=lambda f: -f["yes"])
    return side_by_side(m, p, complaint, now, fs, values) if compare else fs


def side_by_side(m, p: Project, complaint: str, now: dict, fs: list[dict], values: bool = True) -> list[dict]:
    """Step 3."""
    if len(fs) > 1:
        top = fs[:6]
        votes = dict.fromkeys(range(len(top)), 0.0)
        for order in (list(range(len(top))), list(range(len(top)))[::-1]):  # both orders: models like the first answer
            q = head(p, complaint, now) + "Exactly one of these functions contains a small mistake that causes this.\n\n"
            for letter, i in zip(LETTERS, order):
                q += f"{letter}: {top[i]['name']}\n```python\n{view(p, top[i], values, 45)[:3000]}\n```\n\n"
            got = m.choose(q + "Which one contains the mistake? Answer with one letter.", list(LETTERS[:len(top)]))
            for letter, i in zip(LETTERS, order):
                votes[i] += got[letter] / 2
        for i, f in enumerate(top):
            f["vote"] = votes[i]
        fs = sorted(top, key=lambda f: -(f["vote"] + 0.3 * f["yes"])) + fs[6:]
    return fs


FORM = "OLD: the wrong line exactly as in the code\nNEW: the corrected line"


def parse(p: Project, f: dict, answer: str) -> list[dict]:
    """Repairs from an answer. The model often copies the old line slightly wrong: then the closest line counts. And sometimes it copies the line
    as it should be, which is an idea of its own."""
    (a, z), code, out = f["span"], p.lines(f["file"]), []
    clean = lambda s: re.sub(r"\s{2,}# .*$", "", s.strip().strip("`")).strip()
    for o, w in re.findall(r"OLD:[ \t]*(.+?)\s*\n+\s*\W*NEW:[ \t]*(.+)", answer):
        o, w = clean(o), clean(w)
        hits = [k for k in range(a, z + 1) if code[k - 1].strip() == o][:2]
        ideas = [w]
        if not hits and o:
            k = max(range(a, z + 1), key=lambda k: difflib.SequenceMatcher(None, code[k - 1].strip(), o).ratio())
            if difflib.SequenceMatcher(None, code[k - 1].strip(), o).ratio() > 0.8:
                hits, ideas = [k], [w, o]
        for k in hits:
            for new in ideas:
                old = code[k - 1].strip()
                if new and new != old and not any((x["line"], x["new"]) == (k, new) for x in out):
                    out.append({"file": f["file"], "name": f["name"], "line": k, "old": old, "new": new, "why": ""})
    return out


def proposals(m, p: Project, complaint: str, now: dict, f: dict, deep: bool = False) -> list[dict]:
    """Step 4a. Small repairs: one line of the function, written again. Two ways of asking find more than one way asked twice."""
    start = (head(p, complaint, now) + f"The mistake is in {f['name']}. After # you see real values from this run.\n```python\n{view(p, f, True)}\n```\nReal calls:\n{samples(f)}\n")
    one = start + "Find the one wrong line and correct it. Reply in exactly this form, without comments or values:\nWHY: one short sentence\n" + FORM
    many = (start + "Exactly one line is wrong, by a small slip: a swapped sign or comparison, a wrong number, a missing or extra not, min instead of max, a missing step. "
            "Give the five most likely repairs, each for a different line or a different slip, most likely first. No explanations, no values after #. Form for each:\n" + FORM)
    think = (start + "Exactly one line is wrong, by a small slip. First go through the lines that matter: say in a few words what each should do and what it really does. "
             "Then give up to three repairs, most likely first, each in this form without the values after #:\n" + FORM)
    answers = [m.ask(think, 1100)] if deep else [m.ask(one, 260), m.ask(one, 260, 0.9, seed=1), m.ask(many, 600)]
    out = []
    for x in (x for r in answers for x in parse(p, f, r)):
        if not any((x["line"], x["new"]) == (y["line"], y["new"]) for y in out):
            out.append(x)
    return out


def write(p: Project, fix: dict, to: Path) -> bool:
    shutil.copytree(p.dir, to, dirs_exist_ok=True)
    path = to / "src/atelier" / fix["file"]
    lines = path.read_text().split("\n")
    old = lines[fix["line"] - 1]
    lines[fix["line"] - 1] = old[:len(old) - len(old.lstrip())] + fix["new"]
    try:
        ast.parse("\n".join(lines))
    except SyntaxError:
        return False
    path.write_text("\n".join(lines))
    return True


def try_out(p: Project, thing: str, before: dict, fixes: list[dict], tmp: Path) -> list[dict]:
    """Step 4b. Makes all things again with each repair. Keeps repairs that change the thing and crash nothing."""
    def one(job):
        i, fix = job
        d = tmp / f"fix{i}"
        try:
            r = box.world(d, "all") if write(p, fix, d) else None
        finally:
            shutil.rmtree(d, ignore_errors=True)
        if not r or "error" in r or r[thing] == before[thing] or any("Absturz" in r[k] and "Absturz" not in before[k] for k in r):
            return None
        return {**fix, "all": r, "now": r[thing], "others": sum(r[k] != before[k] for k in r) - 1}
    with cf.ThreadPoolExecutor(6) as pool:
        got = [x for x in pool.map(one, enumerate(fixes)) if x]
    same: dict = {}
    for x in got:  # repairs with the same effect are one choice
        same.setdefault(repr(sorted(x["all"].items())), x)
    return list(same.values())


def difference(a: str, b: str) -> str:
    """Only what changed, word by word, with a little around it. Small models overlook one number in a long line."""
    x, y = re.findall(r"\S+|\n", a), re.findall(r"\S+|\n", b)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if tag != "equal":
            left, right = " ".join(x[max(0, i1 - 4):i1]), " ".join(x[i2:i2 + 3])
            out.append(f"… {left} [{' '.join(x[i1:i2])}] {right} …   became   … {left} [{' '.join(y[j1:j2])}] {right} …".replace("\n", " "))
    return "\n".join(out[:12])


def pick(m, p: Project, complaint: str, now: dict, tried: list[dict]) -> list[dict]:
    """Step 5. Each result alone, then side by side. Best first."""
    for x in tried:
        q = (f"A user complained: \"{complaint}\"\nThe thing: {p.about}\nIts input: {p.given[:500]}\n\nBefore the repair:\n{text(now, 1100)}\n\nWhat the repair changed:\n{difference(text(now, 6000), text(x['now'], 6000))[:1500]}\n\n"
             f"The repair in {x['name']}: {x['old']}  became  {x['new']}\n\nIs the complaint settled now, in a sensible way and not by a trick? Answer with one word: yes or no.")
        x["good"] = m.choose(q, ["yes", "no"])["yes"]
    tried = sorted(tried, key=lambda x: -x["good"])
    top = tried[:5]
    if len(top) > 1:
        votes = dict.fromkeys(range(len(top)), 0.0)
        for order in (list(range(len(top))), list(range(len(top)))[::-1]):
            q = f"A user complained: \"{complaint}\"\nThe thing: {p.about}\nIts input: {p.given[:500]}\n\nBefore:\n{text(now, 1100)}\n\nPossible repairs and what each one changes:\n\n"
            for letter, i in zip(LETTERS, order):
                q += f"{letter}: in {top[i]['name']}: {top[i]['old'][:160]}  becomes  {top[i]['new'][:160]}\n{difference(text(now, 6000), text(top[i]['now'], 6000))[:900]}\n\n"
            got = m.choose(q + "Which repair removes the real mistake and gives the user exactly what they expected? Answer with one letter.", list(LETTERS[:len(top)]))
            for letter, i in zip(LETTERS, order):
                votes[i] += got[letter] / 2
        for i, x in enumerate(top):
            x["vote"] = votes[i]
        tried = sorted(top, key=lambda x: -(x["vote"] + x["good"])) + tried[5:]
    return tried


def repair(m, p: Project, thing: str, complaint: str, before: dict, tmp: Path) -> dict:
    """All steps. Looks at three functions, then two more, then thinks longer about the first two; stops as soon as a result convinces."""
    now, seen = record(p, thing)
    fs = suspects(m, p, complaint, now, seen)
    proposed, tried = 0, []
    for functions, deep, enough in ((fs[:3], False, 0.6), (fs[3:5], False, 0.3), (fs[:2], True, 0)):  # the limits come from the development cases
        fixes = [x for f in functions for x in proposals(m, p, complaint, now, f, deep)]
        proposed += len(fixes)
        known = [x["all"] for x in tried]
        fresh = [x for x in try_out(p, thing, before, fixes, tmp) if x["all"] not in known]
        if fresh:
            tried = pick(m, p, complaint, now, tried + fresh)
        if tried and tried[0]["good"] > enough:
            break
    return {"suspects": fs, "proposed": proposed, "tried": tried}
