"""From a complaint about a thing back to the cause, and to a tested repair. Needs a small local model for four short kinds of questions;
everything else is done by running the program.

  1. the thing is made again and every call is recorded         (no model)
  2. how suspicious is each function that took part?            (one-word answers)
  3. which of the most suspicious ones is it?                   (one letter)
  4. small repairs for the first few                            (a few lines)
     each repair is tried out in the sandbox                    (no model)
  5. which result settles the complaint?                        (one-word answers)
"""
import difflib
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


FORM = "OLD: the wrong line exactly as in the code\nNEW: the corrected line"


def parse(c: Case, f: dict, answer: str) -> list[dict]:
    """Repairs from an answer. The model often copies the old line slightly wrong: then the closest line counts. And sometimes it copies the line
    as it should be, which is an idea of its own."""
    code, out = c.code[f["file"]], []
    clean = lambda s: re.sub(r"\s{2,}# .*$", "", s.strip().strip("`")).strip()
    for o, w in re.findall(r"OLD:[ \t]*(.+?)\s*\n+\s*\W*NEW:[ \t]*(.+)", answer):
        o, w = clean(o), clean(w)
        hits = [k for k in f["lines"] if code[k - 1].strip() == o][:2]
        ideas = [w]
        if not hits and o:
            k = max(f["lines"], key=lambda k: difflib.SequenceMatcher(None, code[k - 1].strip(), o).ratio())
            if difflib.SequenceMatcher(None, code[k - 1].strip(), o).ratio() > 0.8:
                hits, ideas = [k], [w, o]
        for k in hits:
            for new in ideas:
                old = code[k - 1].strip()
                if new and new != old and not any((x["line"], x["new"]) == (k, new) for x in out):
                    out.append({"file": f["file"], "name": f["name"], "line": k, "old": old, "new": new, "why": ""})
    return out


def proposals(m, c: Case, f: dict, deep: bool = False) -> list[dict]:
    """Small repairs: one line of the function, written again. Two ways of asking find more than one way asked twice."""
    start = (c.head() + f"The mistake is in {f['name']}. After # you see real values from this run.\n```python\n{c.view(f)}\n```\nReal calls:\n{c.samples(f)}\n")
    one = start + "Find the one wrong line and correct it. Reply in exactly this form, without comments or values:\nWHY: one short sentence\n" + FORM
    many = (start + "Exactly one line is wrong, by a small slip: a swapped sign or comparison, a wrong number, a missing or extra not, min instead of max, a missing step. "
            "Give the five most likely repairs, each for a different line or a different slip, most likely first. No explanations, no values after #. Form for each:\n" + FORM)
    think = (start + "Exactly one line is wrong, by a small slip. First go through the lines that matter: say in a few words what each should do and what it really does. "
             "Then give up to three repairs, most likely first, each in this form without the values after #:\n" + FORM)
    answers = [m.ask(think, 1100)] if deep else [m.ask(one, 260), m.ask(one, 260, 0.9, seed=1), m.ask(many, 600)]
    out = []
    for x in (x for r in answers for x in parse(c, f, r)):
        if not any((x["line"], x["new"]) == (y["line"], y["new"]) for y in out):
            out.append(x)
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


def difference(a: str, b: str) -> str:
    """Only what changed, word by word, with a little around it. Small models overlook one number in a long line."""
    x, y = re.findall(r"\S+|\n", a), re.findall(r"\S+|\n", b)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if tag != "equal":
            left, right = " ".join(x[max(0, i1 - 4):i1]), " ".join(x[i2:i2 + 3])
            out.append(f"… {left} [{' '.join(x[i1:i2])}] {right} …   became   … {left} [{' '.join(y[j1:j2])}] {right} …".replace("\n", " "))
    return "\n".join(out[:12])


def pick(m, c: Case, tried: list[dict]) -> list[dict]:
    """Which result settles the complaint? Each alone, then side by side. Best first."""
    head = f"A user complained: \"{c.complaint}\"\nThe thing: {c.about}\n" + (f"Input:\n{short(c.given, 500)}\n" if c.given else "") + f"\nBefore the repair:\n{short(c.now, 1100)}\n\n"
    for x in tried:
        x["good"] = m.choose(head + f"What the repair changed:\n{difference(c.now, x['now'])[:1500]}\n\nThe repair in {x['name']}: {x['old']}  became  {x['new']}\n\n"
                             "Is the complaint settled now, in a sensible way and not by a trick? Answer with one word: yes or no.", ["yes", "no"])["yes"]
    tried = sorted(tried, key=lambda x: -x["good"])
    top = tried[:5]
    if len(top) > 1:
        votes = dict.fromkeys(range(len(top)), 0.0)
        for order in (list(range(len(top))), list(range(len(top)))[::-1]):  # both orders: models like the first answer
            q = head + "Possible repairs and what each one changes:\n\n"
            for letter, i in zip(LETTERS, order):
                q += f"{letter}: in {top[i]['name']}: {top[i]['old'][:160]}  becomes  {top[i]['new'][:160]}\n{difference(c.now, top[i]['now'])[:900]}\n\n"
            got = m.choose(q + "Which repair removes the real mistake and gives the user exactly what they expected? Answer with one letter.", list(LETTERS[:len(top)]))
            for letter, i in zip(LETTERS, order):
                votes[i] += got[letter] / 2
        for i, x in enumerate(top):
            x["vote"] = votes[i]
        tried = sorted(top, key=lambda x: -(x["vote"] + x["good"])) + tried[5:]
    return tried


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


def repair(e: Engine, m, thing: str, complaint: str, say=lambda s: None) -> dict:
    """Steps 1 to 5. Looks at three functions, then two more, then thinks longer about the first two; stops as soon as a result convinces.
    Returns the suspects and the tested repairs, best first. Changes nothing in the project."""
    v = e.db.versions(thing)[-1]
    run, code = v["run"], sources(e.project)
    made, r = e.remake(run, code, trace=True)
    given = "\n".join(f"{p}:\n{e.db.read(h).decode(errors='replace')}" for p, h in run["inputs"].items())
    name = "what the program prints" if thing == "output" else f"the file {thing}"
    c = Case(f"{name}, made by {' '.join(run['command'])}", given, made.get(thing, b"").decode(errors="replace"), complaint, {p: b.decode(errors="replace") for p, b in code.items()}, r["calls"])
    fs = suspects(m, c, say)
    others = [w for w in e.latest() if w["thing"] != thing or w["run"]["key"] != run["key"]][:8]
    tried, looks = [], set()
    for some, deep, enough in ((fs[:3], False, 0.6), (fs[3:5], False, 0.3), (fs[:2], True, 0)):  # the limits come from experiments/bugmap
        new = len(tried)
        for f in some:
            say(f"Reparaturen für {f['name']} ausprobieren")
            for fix in proposals(m, c, f, deep):
                x = outcome(e, run, thing, changed(code, fix), others)
                if x and x["now"] != c.now and (x["now"], x["others"]) not in looks:
                    looks.add((x["now"], x["others"]))
                    tried.append({**fix, **x})
        if len(tried) > new:
            tried = pick(m, c, tried)
        if tried and tried[0]["good"] > enough:
            break
    return {"case": c, "suspects": fs, "tried": tried}
