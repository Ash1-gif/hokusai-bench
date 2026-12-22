"""Does a second look at the wish help? Fresh orders and changes, checked by code, not by a model.

  .venv/bin/python experiments/blender/wishes.py make|change|again [model]      report: wishes.py report

make: a template adapted to an order with two wishes. change: one sentence about a finished template. Both note the parts before and
after the second look, so the comparison is paired. again: is a complaint about the whole object told apart from a change?
Orders, sentences and checks were written before the first result. Results: wishes-results.jsonl.
"""

import colorsys
import json
import re
import sys
import tempfile
import time
from pathlib import Path

from atelier.config import load_config
from atelier.euler import edit, studio
from atelier.euler.parts import extents
from atelier.euler.start import find, templates

OUT = Path(__file__).parent / "wishes-results.jsonl"


# The second look was measured here and not taken into the app: 32 of 32 wishes before and after for new orders, one good change
# spoiled, 10 seconds more for each order.
def color_word(value: str) -> str:
    """The everyday name of a hex colour: small models do not read #3a5f9d as blue."""
    h, l, s = colorsys.rgb_to_hls(*(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    h *= 360
    if l < 0.12:
        return "black"
    if l > 0.93 or (l > 0.85 and s < 0.35):
        return "white"
    if s < 0.13:
        return "grey"
    if 12 <= h < 48 and (l < 0.36 or s < 0.45):
        return "brown"
    if (h >= 320 or h < 12) and l > 0.68:
        return "pink"
    for end, name in ((14, "red"), (40, "orange"), (68, "yellow"), (165, "green"), (195, "turquoise"), (255, "blue"), (292, "purple"), (338, "pink")):
        if h < end:
            return name
    return "red"


def facts(parts: list[dict], before: list[dict] | None = None) -> str:
    """The object as short lines, with what is new or different if there was one before."""
    old, lines = {p["name"]: p for p in before or []}, []
    for p in parts:
        size, was = extents(p), old.get(p["name"])
        line = f"{p['name']}: {color_word(p['color'])} {p['shape']}, {' x '.join(f'{v:.2g}' for v in size)} m, on {p['on']}"
        if p.get("mirror") or p.get("around", 1) > 1:
            line += f", {2 if p.get('mirror') else p['around']} pieces"
        if before is not None:
            diff = ["NEW"] if was is None else [f"was {color_word(was['color'])}"] if color_word(was["color"]) != color_word(p["color"]) else []
            if was is not None and any(abs(a - b) > 0.02 * max(a, b) for a, b in zip(size, extents(was))):
                diff.append(f"was {' x '.join(f'{v:.2g}' for v in extents(was))} m")
            line += f" ({', '.join(diff)})" if diff else ""
        lines.append(line)
    lines += [f"{n}: REMOVED" for n in old if n not in {p["name"] for p in parts}]
    return "\n".join(lines)


MISSING = {"type": "object", "additionalProperties": False, "required": ["wishes"], "properties": {"wishes": {
    "type": "array", "minItems": 1, "maxItems": 4, "items": {"type": "object", "additionalProperties": False, "required": ["wish", "part", "done"], "properties": {
        "wish": {"type": "string", "maxLength": 80}, "part": {"type": "string", "maxLength": 40}, "done": {"type": "string", "enum": ["yes", "no"]}}}}}}


def missing_prompt(text: str, parts: list[dict], before: list[dict] | None = None) -> str:
    """One question for every kind of wish: split it up and look each piece up in the list."""
    return (f"A user said: {text}\n\nThis 3D object is there now, width x depth x height per part:\n{facts(parts, before)}\n\n"
            "Split what the user said into its single wishes, only what was really said: each color, each extra thing, each size. "
            "For each wish name the part of the list that fulfils it, or none. "
            "done: yes only if that part is in the list and has the color or size the user wants, otherwise no.")


def missing(answer: dict, parts: list[dict]) -> list[str]:
    """Wishes still open. A thing whose part is not in the list is open, whatever the model says about it."""
    names = {p["name"] for p in parts}
    return [w["wish"] for w in answer["wishes"] if w["done"] == "no" or w["part"] not in names]


def adapt(s, text: str, base: str) -> list[dict]:
    """A template adapted to the sentence, without building it."""
    template = templates()[base]["parts"]
    return edit.apply_edit(template, s.ask([{"role": "user", "content": studio.adapt_text(text, base)}], edit.edit_schema(template), 0.6, 42)["json"])


def second_look(s, text: str, parts: list[dict], before: list[dict] | None = None) -> tuple[list[str], list[dict]]:
    """Which wishes are still open, and the object with one try to fulfil them. Same rule for every object and every wish."""
    look = s.ask([{"role": "user", "content": missing_prompt(text, parts, before)}], MISSING, 0, 42)["json"]
    if not (todo := missing(look, parts)):
        return [], parts
    wish = "Still missing, do exactly this and nothing else: " + "; ".join(todo)
    answer = s.ask([{"role": "user", "content": studio.change_text(parts, wish)}], edit.change_schema(parts), 0.3, 43)["json"]
    return todo, parts if answer.get("rebuild") else edit.revise(parts, answer)


def named(parts, rx):
    return [p for p in parts if re.search(rx, p["name"], re.I)]


def col(rx, *words):
    return lambda old, new: any(color_word(p["color"]) in words for p in named(new, rx))


def has(rx, *words):
    known = lambda old: {p["name"] for p in old}
    return lambda old, new: any(p["name"] not in known(old) and (not words or color_word(p["color"]) in words) for p in named(new, rx))


def gone(rx):
    return lambda old, new: not named(new, rx)


def size(name, axis, low, high=99.0):
    """axis: 0 to 2, or None for the longest side."""
    def test(old, new):
        a, b = (next((p for p in q if p["name"] == name), None) for q in (old, new))
        if not a or not b:
            return False
        x, y = (max(extents(p)) if axis is None else extents(p)[axis] for p in (a, b))
        return low <= y / x <= high
    return test


def shape(name, *kinds):
    return lambda old, new: any(p["name"] == name and p["shape"] in kinds for p in new)


GOLD = ("yellow", "orange", "brown")
ORDERS = [
    ("Build a red penguin with a blue scarf", "penguin", [col("body", "red"), has("scarf", "blue")]),
    ("Build a white teapot with a blue lid", "teapot", [col("body", "white"), col("^lid$", "blue")]),
    ("Build a golden robot with wings", "robot", [col("body", *GOLD), has("wing")]),
    ("Build a pink castle with green flags", "castle", [col("wall|gate|tower", "pink"), col("^flag$", "green")]),
    ("Build a yellow rocket with a round window", "rocket", [col("steps", "yellow"), has("window|porthole")]),
    ("Build a black umbrella with a red handle", "umbrella", [col("canopy", "black"), col("handle", "red")]),
    ("Build a cactus with sunglasses in a blue pot", "cactus", [has("glass"), col("^pot$", "blue")]),
    ("Build a white duck with a top hat", "duck", [col("body", "white"), has("hat")]),
    ("Build a green guitar with a star on it", "guitar", [col("body", "green"), has("star")]),
    ("Build a white windmill with red wings", "windmill", [col("tower", "white"), col("wing", "red")]),
    ("Build a grey owl with a book", "owl", [col("body", "grey"), has("book")]),
    ("Build a green bus with a surfboard on the roof", "bus", [col("body", "green"), has("surf|board")]),
    ("Build a chocolate brown cake with a big strawberry on top", "cake", [col("icing", "brown"), has("strawberry")]),
    ("Build a purple telescope with a small flag", "telescope", [col("main_tube", "purple"), has("flag")]),
    ("Build a sword with a green blade and a red gem", "sword", [col("^blade$", "green"), has("gem|ruby|jewel", "red")]),
    ("Build a bed with an orange blanket and a teddy bear", "bed", [col("blanket", "orange"), has("teddy|bear")]),
]
CHANGES = [
    ("car", "make it longer", [size("body", 1, 1.1)]),
    ("snowman", "make the nose much longer", [size("nose", None, 1.3)]),
    ("bicycle", "bigger wheels please", [size("front_wheel", None, 1.05), size("rear_wheel", None, 1.05)]),
    ("piano", "paint the whole piano white", [col("^body$", "white"), col("lid_board", "white"), col("flap_left", "white")]),
    ("castle", "remove the flag", [gone("^flag$")]),
    ("rocket", "add flames at the bottom", [has("flame|fire")]),
    ("snowman", "give it a broom", [has("broom")]),
    ("shield", "make the stripe black", [col("stripe", "black")]),
    ("owl", "the eyes should be green and bigger", [col("eye_left", "green"), size("eye_left", None, 1.1)]),
    ("wizard_hat", "make the tip taller", [size("crown_tip", 2, 1.1)]),
    ("bus", "add a red sign on the roof", [has("sign", "red")]),
    ("guitar", "blue body and a shorter neck", [col("body", "blue"), size("neck", None, 0.2, 0.95)]),
    ("windmill", "make the tower twice as tall", [size("tower", 2, 1.6)]),
    ("robot", "remove the antenna and make the head round", [gone("antenna"), shape("head", "sphere", "dome", "turned")]),
]
# Which old parts may differ, per sentence. Everything else that changed or went away is damage nobody asked for.
MAY = {"make it longer": ".", "make the nose much longer": "^nose$", "bigger wheels please": "wheel|rim|hub|fork|stay", "paint the whole piano white": ".",
       "remove the flag": "flag", "add flames at the bottom": "^$", "give it a broom": "^$", "make the stripe black": "stripe|^bar$",
       "the eyes should be green and bigger": "eye|pupil", "make the tip taller": "tip", "add a red sign on the roof": "^$",
       "blue body and a shorter neck": "body|top_part|neck|fingerboard|headstock|string|peg", "make the tower twice as tall": "tower|cap",
       "remove the antenna and make the head round": "antenna|head"}
# Written after the answer format changed, before its first result: does it hold for sentences it was not made for?
FRESH = [
    ("excavator", "put a small flag on the cabin", [has("flag")], "^$"),
    ("teapot", "take the lid off", [gone("^lid$")], "lid"),
    ("motorcycle", "add a basket at the back", [has("basket|box")], "^$"),
    ("sofa", "make it green", [lambda old, new: sum(color_word(p["color"]) == "green" for p in new) >= 2], "."),
    ("pig", "give it a little crown", [has("crown")], "^$"),
    ("trophy", "remove the handles", [gone("handle")], "handle"),
    ("clock", "die Zeiger sollen rot sein", [col("hand|pointer|minute|hour", "red")], "hand|pointer|minute|hour"),
    ("helicopter", "longer rotor blades", [lambda old, new: any(size(p["name"], None, 1.1)(old, new) for p in named(old, "blade|rotor"))], "blade|rotor"),
    ("tractor", "add a chimney", [has("chimney|exhaust|pipe|stack")], "^$"),
    ("mailbox", "a yellow box, and put a bird on top", [col("box|body", "yellow"), has("bird|body|head")], "box|body|door|roof|top|front|back|arch"),
    ("burger", "one more slice of cheese please", [has("cheese")], "^$"),
    ("violin", "ohne Saiten bitte", [gone("string")], "string|bridge"),
]


def damage(old, new, may):
    now = {p["name"]: p for p in new}
    same = lambda p, q: q and p["color"] == q["color"] and p["shape"] == q["shape"] and p["on"] == q["on"] and all(
        abs(a - b) < 0.02 * max(a, b, 0.01) for a, b in zip(extents(p), extents(q))) and [round(float(v), 3) for v in p.get("shift") or [0, 0, 0]] == [
        round(float(v), 3) for v in q.get("shift") or [0, 0, 0]]
    return [p["name"] for p in old if not re.search(may, p["name"], re.I) and not same(p, now.get(p["name"]))]


AGAIN = [("car", t) for t in ("this does not look like a car", "das sieht nicht wie ein Auto aus", "looks terrible, try again", "nobody would recognise this",
                              "I don't like it at all, do it again", "this is not what I wanted", "completely wrong", "looks more like a toaster")]
KEEP = [("car", t) for t in ("the wheels look strange, make them smaller", "the color is ugly, make it green", "it is too long", "the windows are wrong, they should be black",
                             "add a spoiler, it looks boring", "make it wider and flatter", "I don't like the roof rack, remove it", "mach es höher")]


def save(row):
    with OUT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def run(kind, wanted):
    studio.emit = lambda *a, **k: None
    with tempfile.TemporaryDirectory() as tmp:
        studio.data_dir = lambda: Path(tmp)
        s = studio.Studio(load_config())
        model = next(m["name"] for m in s.usable() if m["name"].lower().startswith(wanted))
        s.load(model)
        try:
            if kind == "again":
                for (name, text), want in [*((c, True) for c in AGAIN), *((c, False) for c in KEEP)]:
                    a = s.ask([{"role": "user", "content": studio.change_text(templates()[name]["parts"], text)}], edit.change_schema(templates()[name]["parts"]), 0.3, 42)["json"]
                    print("ok " if bool(a.get("rebuild")) == want else "BAD", text, json.dumps(a)[:110], flush=True)
                    save({"kind": kind, "model": model, "text": text, "want": want, "got": bool(a.get("rebuild"))})
                return
            if kind in ("change2", "fresh"):  # the new answer format, without the second look
                for name, text, checks, may in ([(*c, MAY[c[1]]) for c in CHANGES] if kind == "change2" else FRESH):
                    old, t0 = templates()[name]["parts"], time.perf_counter()
                    try:
                        a = s.ask([{"role": "user", "content": studio.change_text(old, text)}], edit.change_schema(old), 0.3, 42)["json"]
                        new = old if a.get("rebuild") else edit.revise(old, a)
                    except (ValueError, KeyError) as exc:
                        a, new = {"error": str(exc)[:100]}, old
                    ok, hurt, t = [bool(c(old, new)) for c in checks], damage(old, new, may), round(time.perf_counter() - t0, 1)
                    print(f"{sum(ok)} of {len(ok)}  {t:4.0f} s  {text}  | damage {hurt}  | {json.dumps(a)[:150]}", flush=True)
                    save({"kind": kind, "model": model, "text": text, "first": ok, "damage": hurt, "seconds": [t], "parts": [new], "answer": a})
                return
            for row in (ORDERS if kind == "make" else [(t, n, c) for n, t, c in CHANGES]):
                text, name, checks = row
                old, t0 = templates()[name]["parts"], time.perf_counter()
                assert kind == "change" or find(text) == name, (text, find(text))
                try:
                    if kind == "make":
                        first = adapt(s, text, name)
                    else:
                        a = s.ask([{"role": "user", "content": studio.change_text(old, text)}], edit.change_schema(old), 0.3, 42)["json"]
                        first = old if a.get("rebuild") else edit.revise(old, a)
                    t1 = time.perf_counter()
                    open_, second = second_look(s, text, first, None if kind == "make" else old)
                except (ValueError, KeyError) as exc:
                    print("failed", text, exc)
                    save({"kind": "failed", "of": kind, "model": model, "text": text, "error": str(exc)[:200]})
                    continue
                t2 = time.perf_counter()
                a, b = [c(old, first) for c in checks], [c(old, second) for c in checks]
                print(f"{sum(a)}->{sum(b)} of {len(checks)}  {t1 - t0:4.0f}+{t2 - t1:.0f} s  {text}  | open: {open_}", flush=True)
                save({"kind": kind, "model": model, "text": text, "first": a, "second": b, "open": open_, "seconds": [round(t1 - t0, 1), round(t2 - t1, 1)], "parts": [first, second]})
        finally:
            s.close()


def report():
    rows = [json.loads(x) for x in OUT.read_text(encoding="utf-8").splitlines()]
    for model in sorted({r["model"] for r in rows}):
        for kind in ("make", "change"):
            r = [x for x in rows if x["kind"] == kind and x["model"] == model]
            if r:
                false = sum(bool(x["open"]) and all(x["first"]) for x in r)
                print(f"{model} {kind}: {sum(sum(x['first']) for x in r)} -> {sum(sum(x['second']) for x in r)} of {sum(len(x['first']) for x in r)} wishes, "
                      f"worse {sum(sum(x['second']) < sum(x['first']) for x in r)}, false alarms {false}, {sum(x['seconds'][1] for x in r) / len(r):.0f} s more")
        for kind in ("change", "change2", "fresh"):
            r = [x for x in rows if x["kind"] == kind and x["model"] == model]
            if r:
                name = {t: n for n, t, _ in CHANGES}
                hurt = [x["damage"] if "damage" in x else damage(templates()[name[x["text"]]]["parts"], x["parts"][0], MAY[x["text"]]) for x in r]
                print(f"{model} {kind}: {sum(sum(x['first']) for x in r)} of {sum(len(x['first']) for x in r)} wishes, damage in {sum(map(bool, hurt))} of {len(r)}, "
                      f"clean {sum(all(x['first']) and not h for x, h in zip(r, hurt))}, {sum(x['seconds'][0] for x in r) / len(r):.0f} s, longest {max(x['seconds'][0] for x in r):.0f} s")
        r = [x for x in rows if x["kind"] == "again" and x["model"] == model]
        if r:
            print(f"{model} again: {sum(x['want'] == x['got'] for x in r)} of {len(r)}, needless rebuilds {sum(x['got'] and not x['want'] for x in r)}")


if __name__ == "__main__":
    report() if sys.argv[1] == "report" else run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "qwen3.5-9b")
