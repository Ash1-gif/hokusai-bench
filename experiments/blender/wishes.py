"""Does a second look at the wish help? Fresh orders and changes, checked by code, not by a model.

  .venv/bin/python experiments/blender/wishes.py make|change|again [model]      report: wishes.py report

make: a template adapted to an order with two wishes. change: one sentence about a finished template. Both note the parts before and
after the second look, so the comparison is paired. again: is a complaint about the whole object told apart from a change?
Orders, sentences and checks were written before the first result. Results: wishes-results.jsonl.
"""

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


def named(parts, rx):
    return [p for p in parts if re.search(rx, p["name"], re.I)]


def col(rx, *words):
    return lambda old, new: any(edit.color_word(p["color"]) in words for p in named(new, rx))


def has(rx, *words):
    known = lambda old: {p["name"] for p in old}
    return lambda old, new: any(p["name"] not in known(old) and (not words or edit.color_word(p["color"]) in words) for p in named(new, rx))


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
            for row in (ORDERS if kind == "make" else [(t, n, c) for n, t, c in CHANGES]):
                text, name, checks = row
                old, t0 = templates()[name]["parts"], time.perf_counter()
                assert kind == "change" or find(text) == name, (text, find(text))
                try:
                    if kind == "make":
                        first = s.adapt(text, name)
                    else:
                        a = s.ask([{"role": "user", "content": studio.change_text(old, text)}], edit.change_schema(old), 0.3, 42)["json"]
                        first = old if a.get("rebuild") else edit.revise(old, a)
                    t1 = time.perf_counter()
                    open_, second = s.second_look(text, first, None if kind == "make" else old)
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
        r = [x for x in rows if x["kind"] == "again" and x["model"] == model]
        if r:
            print(f"{model} again: {sum(x['want'] == x['got'] for x in r)} of {len(r)}, needless rebuilds {sum(x['got'] and not x['want'] for x in r)}")


if __name__ == "__main__":
    report() if sys.argv[1] == "report" else run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "qwen3.5-9b")
