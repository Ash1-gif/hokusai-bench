"""From a complaint about a thing back to the cause, and to a tested repair. Needs a small local model for four short kinds of questions;
everything else is done by running the program.

  1. the thing is made again and every call is recorded         (no model)
  2. how suspicious is each function that took part?            (one-word answers)
  3. which of the most suspicious ones is it?                   (one letter)
  4. small repairs for the first few                            (a few lines)
     each repair is tried out in the sandbox                    (no model)
  5. which result settles the complaint?                        (one-word answers)
"""
import re

from engine import Engine, functions, sources

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def short(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n * 3 // 4] + "\n…\n" + text[-n // 4:]


class Case:
    def __init__(self, about: str, given: str, now: str, complaint: str, code: dict[str, str], calls: list[dict]):
        self.about, self.given, self.now, self.complaint, self.code = about, given, now, complaint, {p: s.split("\n") for p, s in code.items()}
        self.fs = {}
        spans = {(p, f["line"]): f for p, s in code.items() for f in functions(s)}
        for c in calls:
            f = spans.get((c["file"], c["line"]))
            if not f or c["line"] == 0 and c is not calls[0]:
                continue
            g = self.fs.setdefault((c["file"], c["line"]), {"file": c["file"], "name": f["name"], "doc": f["doc"], "lines": f["lines"], "calls": [], "count": 0})
            g["count"] += 1
            if len(g["calls"]) < 12 and (c["in"], c["out"]) not in [(x["in"], x["out"]) for x in g["calls"]]:
                g["calls"].append(c)

    def head(self) -> str:
        return (f"A user complains about a program: \"{self.complaint}\"\nThe thing: {self.about}\n" + (f"Input:\n{short(self.given, 500)}\n" if self.given else "")
                + f"What the program made of it now:\n{short(self.now, 900)}\n\n")

    def samples(self, f: dict, n: int = 3) -> str:
        return "\n".join(f"  ({', '.join(f'{a}={b}' for a, b in c['in'].items())}) returned {c['out']}"[:420] for c in f["calls"][:n])

    def view(self, f: dict, limit: int = 70) -> str:
        """The code, and after # what each line really set in the first recorded calls. Long functions: only what ran."""
        code = self.code[f["file"]]
        a = f["lines"][0]
        notes, ran = {}, set()
        for c in f["calls"][:3]:
            for line, diff in c.get("lines", []):
                ran.add(line)
                if diff and line != a:
                    s = ", ".join(f"{k}={v[:70]}" for k, v in list(diff.items())[:3])
                    if len(notes.setdefault(line, [])) < 2 and s not in notes[line]:
                        notes[line].append(s)
        keep = f["lines"]
        if len(keep) > limit and ran:
            keep = [g for g in keep if ran & {g - 1, g, g + 1} or g < a + 2][:limit * 2]
        out, last = [], a - 1
        for g in keep:
            if g != last + 1:
                out.append("    ...")
            out.append(code[g - 1] + (f"   # {' | '.join(notes[g])}" if g in notes else ""))
            last = g
        return "\n".join(out)[:7000]


def suspects(m, c: Case, say=lambda s: None) -> list[dict]:
    fs = list(c.fs.values())
    for i, f in enumerate(fs):
        say(f"{i + 1} von {len(fs)}: {f['name']}")
        f["yes"] = m.choose(c.head() + f"This function took part, {f['file']}, {f['name']}, called {f['count']} times:\n```python\n{c.view(f)}\n```\nReal calls:\n{c.samples(f)}\n"
                            "Read the code closely. Does this function contain a mistake, such as a wrong sign, a wrong number, a wrong comparison or a missing step, "
                            "that explains the complaint? Answer with one word: yes or no.", ["yes", "no"])["yes"]
    return sorted(fs, key=lambda f: -f["yes"])


def proposals(m, c: Case, f: dict, n: int = 3) -> list[dict]:
    """Small repairs: one line of the function, written again."""
    code, out = c.code[f["file"]], []
    q = (c.head() + f"The mistake is in {f['name']}. After # you see real values from this run.\n```python\n{c.view(f)}\n```\nReal calls:\n{c.samples(f)}\n"
         "Find the one wrong line and correct it. Reply in exactly this form, without the values after #:\nWHY: one short sentence\nOLD: the wrong line exactly as in the code\nNEW: the corrected line")
    for i in range(n):
        r = m.ask(q, 260, 0.0 if i == 0 else 0.9, seed=i)
        got = {k: re.search(k + r":[ \t]*(.+)", r) for k in ("WHY", "OLD", "NEW")}
        if not got["OLD"] or not got["NEW"]:
            continue
        old, new = (re.sub(r"\s{3}# .*$", "", got[k][1].strip().strip("`")).strip() for k in ("OLD", "NEW"))
        for k in [k for k in f["lines"] if code[k - 1].strip() == old][:2]:
            if new and old != new and not any((x["line"], x["new"]) == (k, new) for x in out):
                out.append({"file": f["file"], "name": f["name"], "line": k, "old": old, "new": new, "why": (got["WHY"] or [0, ""])[1].strip()[:200]})
    return out


def changed(code: dict[str, bytes], fix: dict) -> dict[str, bytes]:
    lines = code[fix["file"]].decode().split("\n")
    old = lines[fix["line"] - 1]
    lines[fix["line"] - 1] = old[:len(old) - len(old.lstrip())] + fix["new"]
    return {**code, fix["file"]: "\n".join(lines).encode()}


def outcome(e: Engine, run: dict, thing: str, code: dict[str, bytes], others: list[dict]) -> dict | None:
    """The thing with this code, and how many other known things look different or break."""
    made, r = e.remake(run, code)
    if thing not in made or r["crash"] and not run["crash"]:
        return None
    side = 0
    for v in others:
        again, s = e.remake(v["run"], code)
        if s["crash"] and not v["run"]["crash"]:
            return None
        side += again.get(v["thing"]) != e.db.read(v["hash"])
    return {"now": made[thing].decode(errors="replace"), "others": side}


def pick(m, c: Case, tried: list[dict]) -> list[dict]:
    for x in tried:
        x["good"] = m.choose(f"A user complained: \"{c.complaint}\"\nThe thing: {c.about}\n" + (f"Input:\n{short(c.given, 500)}\n" if c.given else "")
                             + f"\nBefore the repair:\n{short(c.now, 1300)}\n\nAfter the repair:\n{short(x['now'], 1300)}\n\nThe repair: {x['old']}  became  {x['new']}\n\n"
                             "Is the complaint settled now, in a sensible way? Answer with one word: yes or no.", ["yes", "no"])["yes"]
    return sorted(tried, key=lambda x: -x["good"])


def earlier(e: Engine, thing: str, run: dict) -> dict | None:
    """Did this thing look different before, from the same command and input? Then a change to the code did it, and trying out says which."""
    same = lambda r: (r["command"], r["inputs"], r["stdin"]) == (run["command"], run["inputs"], run["stdin"])
    vs = [v for v in e.db.versions(thing) if same(v["run"])]
    now, _ = e.remake(run)
    for v in reversed(vs):
        if e.db.read(v["hash"]) != now.get(thing):
            because = e.blame(v, v["run"], sources(e.project))
            if because:
                return {"run": v["run"]["key"], "look": e.db.read(v["hash"]).decode(errors="replace"), "because": because}
    return None


def repair(e: Engine, m, thing: str, complaint: str, say=lambda s: None, functions_tried: int = 5, tries: int = 3) -> dict:
    """Steps 1 to 5. Returns the suspects and the tested repairs, best first. Changes nothing in the project."""
    v = e.db.versions(thing)[-1]
    run, code = v["run"], sources(e.project)
    made, r = e.remake(run, code, trace=True)
    given = "\n".join(f"{p}:\n{e.db.read(h).decode(errors='replace')}" for p, h in run["inputs"].items())
    name = "what the program prints" if thing == "output" else f"the file {thing}"
    c = Case(f"{name}, made by {' '.join(run['command'])}", given, made.get(thing, b"").decode(errors="replace"), complaint, {p: b.decode(errors="replace") for p, b in code.items()}, r["calls"])
    fs = suspects(m, c, say)
    others = [w for w in e.latest() if w["thing"] != thing or w["run"]["key"] != run["key"]][:8]
    tried, looks = [], set()
    for f in fs[:functions_tried]:
        say(f"Reparaturen für {f['name']} ausprobieren")
        for fix in proposals(m, c, f, tries):
            try:
                x = outcome(e, run, thing, changed(code, fix), others)
            except SyntaxError:
                x = None
            if x and x["now"] != c.now and (x["now"], x["others"]) not in looks:
                looks.add((x["now"], x["others"]))
                tried.append({**fix, **x})
    return {"case": c, "suspects": fs, "tried": pick(m, c, tried)}
