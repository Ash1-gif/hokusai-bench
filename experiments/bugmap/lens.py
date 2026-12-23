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


def proposals(m, p: Project, complaint: str, now: dict, f: dict, n: int) -> list[dict]:
    """Step 4a. Small repairs: one line of the function, written again."""
    a, z = f["span"]
    code = p.lines(f["file"])
    q = (head(p, complaint, now) + f"The mistake is in {f['name']}. After # you see real values from this run.\n```python\n{view(p, f, True)}\n```\nReal calls:\n{samples(f)}\n"
         "Find the one wrong line and correct it. Reply in exactly this form, without comments or values:\nWHY: one short sentence\nOLD: the wrong line exactly as in the code\nNEW: the corrected line")
    out = []
    for i in range(n):
        r = m.ask(q, 260, 0.0 if i == 0 else 0.9, seed=i)
        old, new = re.search(r"OLD:[ \t]*(.+)", r), re.search(r"NEW:[ \t]*(.+)", r)
        if not old or not new:
            continue
        clean = lambda s: re.sub(r"\s{3}# .*$", "", s.strip().strip("`")).strip()
        o, w = clean(old[1]), clean(new[1])
        hits = [k for k in range(a, z + 1) if code[k - 1].strip() == o]
        if len(hits) >= 1 and o != w and w:
            for k in hits[:2]:
                fix = {"file": f["file"], "line": k, "old": o, "new": w, "name": f["name"], "why": (re.search(r"WHY:[ \t]*(.+)", r) or [0, ""])[1][:200]}
                if fix not in out and not any(x["line"] == k and x["new"] == w for x in out):
                    out.append(fix)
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


def pick(m, p: Project, complaint: str, now: dict, tried: list[dict]) -> list[dict]:
    """Step 5. Each result alone: is the complaint settled? Best first."""
    for x in tried:
        q = (f"A user complained: \"{complaint}\"\nThe thing: {p.about}\nIts input: {p.given[:500]}\n\nBefore the repair:\n{text(now, 1300)}\n\nAfter the repair:\n{text(x['now'], 1300)}\n\n"
             f"The repair: {x['old']}  became  {x['new']}\n\nIs the complaint settled now, in a sensible way? Answer with one word: yes or no.")
        x["good"] = m.choose(q, ["yes", "no"])["yes"]
    return sorted(tried, key=lambda x: -x["good"])


def repair(m, p: Project, thing: str, complaint: str, before: dict, tmp: Path, functions: int = 5, tries: int = 3, fs: list[dict] | None = None) -> dict:
    now, seen = record(p, thing)
    fs = fs if fs is not None else suspects(m, p, complaint, now, seen)
    fixes = [x for f in fs[:functions] for x in proposals(m, p, complaint, now, f, tries)]
    tried = pick(m, p, complaint, now, try_out(p, thing, before, fixes, tmp))
    return {"suspects": fs, "proposed": len(fixes), "tried": tried}
