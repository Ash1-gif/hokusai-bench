"""Change a finished object by one sentence ("the tip is too pointed, make it round"). Everything else stays.

  .venv/bin/python experiments/blender/revise.py --models qwen3.5-9b

The model only names what changes, our code applies it to the parts list. Parts it does not name cannot change.
Results: revise-results.jsonl, pictures before and after in work/revise-*.
"""

import argparse
import json
import time

from blueprint import _num, _pos, COMMON_EN, COMMON_FIELDS, CTX, HERE, LIBRARY_FILE, SCHEMA, SIDES, SIZE_FIELDS, build, extents, family
from host import Blender
from run import LLAMA, MODELS

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.detect import gguf
from atelier.server import LlamaServer, server_args

# 2: whole object or single parts, never both (a 9B model stretched the object and the part). bigger, longer and thicker
#    instead of a factor per axis (it made wheels wider, not bigger). A part removed and added again is replaced, and
#    what sits on a removed part goes with it (flames without candles).
# 3: longer works along the longest side of a box, taller is the height. Before, longer always meant the height, so correct
#    answers of both models left lying boxes (rotor blades) as long as they were.
VERSION = 3
FACTORS = {"type": "array", "items": _num, "minItems": 3, "maxItems": 3}
GUIDE = """The list describes a finished 3D object. The user wants a change. Answer only with what changes, every part you do not name stays exactly as it is.
Either the whole object changes its proportions:
- stretch: factors for width, depth and height of the whole object, for example [1.3, 1, 1] for wider.
Or single parts change:
- change: name of a part and only the fields that become different:
  shape: box, sphere, cylinder, cone, torus or dome (half a ball, for rounded tips and roofs). color: hex.
  bigger: factor for the whole part. longer: factor only for its longest side. taller: factor only for its height. thicker: factor only across its longest side. 1.5 = half as much again, 0.7 = smaller.
  move [x, y, z]: metres, x negative = left, y negative = to the front, z positive = up.
  tilt: degrees by which the part swings open backwards.
- remove: names of parts that go away.
- add: new parts in the same format as the list.
If the user means several parts, for example all wheels, name each of them. Leave lists empty if nothing is needed."""


def schema(parts: list[dict]) -> dict:
    name = {"type": "string", "enum": [p["name"] for p in parts]}
    change = {"type": "object", "additionalProperties": False, "required": ["name"], "properties": {
        "name": name, "shape": {"type": "string", "enum": list(SIZE_FIELDS)}, "color": COMMON_FIELDS["color"],
        "bigger": _num, "longer": _num, "taller": _num, "thicker": _num, "move": _pos, "tilt": _num}}
    return {"anyOf": [
        {"type": "object", "additionalProperties": False, "required": ["stretch"], "properties": {"stretch": FACTORS}},
        {"type": "object", "additionalProperties": False, "required": ["change", "remove", "add"], "properties": {
            "change": {"type": "array", "maxItems": 20, "items": change},
            "remove": {"type": "array", "maxItems": 20, "items": name},
            "add": {"type": "array", "maxItems": 8, "items": SCHEMA["properties"]["parts"]["items"]}}}]}


def resize(p: dict, factors: list[float], shape: str | None = None) -> dict:
    """The part with new sizes, and in a new shape if wanted: it keeps the room the old shape took."""
    x, y, z = (e * min(10.0, max(0.1, abs(float(f)) or 1.0)) for e, f in zip(extents(p), factors))
    kind = shape or p["shape"]
    size = {"width": x, "depth": y, "height": z, "length": z, "thickness": z, "diameter": (x * y) ** 0.5}
    if kind == "sphere":
        size["diameter"] = (x * y * z) ** (1 / 3)
    kept = {k: v for k, v in p.items() if k not in size}
    return {**kept, "shape": kind, **{k: round(size[k], 4) for k in SIZE_FIELDS[kind]}}


def long_axis(p: dict) -> int:
    """Round shapes have their length along z, a box where it is longest."""
    e = extents(p)
    return 2 if p["shape"] != "box" or e[2] >= max(e) else e.index(max(e))


def stretch(parts: list[dict], factors: list[float]) -> list[dict]:
    f = [min(4.0, max(0.25, abs(float(v)) or 1.0)) for v in factors]
    out = []
    for p in parts:
        own = {"left": (f[2], f[1], f[0]), "right": (f[2], f[1], f[0]), "front": (f[0], f[2], f[1]),
               "back": (f[0], f[2], f[1])}.get(p.get("points", "up"), f)
        q = resize(p, own)
        if p.get("shift"):
            q["shift"] = [round(float(v) * k, 4) for v, k in zip(p["shift"], f)]
        out.append(q)
    return out


def revise(parts: list[dict], edit: dict) -> list[dict]:
    if "stretch" in edit:
        return stretch(parts, edit["stretch"])
    base = {p["name"]: dict(p) for p in parts}
    new = {p["name"]: p for p in edit["add"]}
    for c in edit["change"]:
        p = base.get(c["name"])
        if p is None:
            continue
        big, long, tall, thick = (float(c.get(k, 1)) for k in ("bigger", "longer", "taller", "thicker"))
        if c.get("shape", p["shape"]) != p["shape"] or (big, long, tall, thick) != (1, 1, 1, 1):
            f = [big * (long if axis == long_axis(p) else thick) for axis in range(3)]
            p = resize(p, [f[0], f[1], f[2] * tall], c.get("shape"))
        if any(c.get("move", [])):
            p["shift"] = [round(float(a) + float(m), 4) for a, m in zip(p.get("shift") or [0, 0, 0], c["move"])]
        if "color" in c:
            p["color"] = c["color"]
        if c.get("tilt", p.get("tilt", 0)) != p.get("tilt", 0):
            p["tilt"] = c["tilt"]
        base[c["name"]] = p
    replaced = set(edit["remove"]) & set(new) & set(base)
    base.update({n: new.pop(n) for n in replaced})
    gone: set[str] = set()
    for n in edit["remove"]:
        if n in base and n not in replaced:
            along = set(family(n, parts)) - replaced
            gone |= along if len(along) <= len(parts) / 2 else {n}  # never take half of the object along
    if gone >= set(base):
        gone = set()

    def anchor(p: dict) -> dict:  # what stays although its part went moves to the part below
        while p["on"] in gone:
            p = {**p, "on": base[p["on"]]["on"], "side": base[p["on"]]["side"]}
        return p

    return [anchor(p) for n, p in base.items() if n not in gone] + [anchor(p) for n, p in new.items() if n not in base]


def ask(client: ChatClient, parts: list[dict], wish: str, seed: int = 42) -> tuple[dict, object]:
    prompt = (f"{GUIDE}\n{COMMON_EN}\n\nObject:\n{json.dumps({'parts': parts}, ensure_ascii=False)}\n\nThe user says: {wish}")
    comp = client.chat([{"role": "user", "content": prompt}], max_tokens=2048, temperature=0.3, seed=seed, reasoning="off",
                       response_format={"type": "json_schema", "json_schema": {"name": "edit", "strict": True, "schema": schema(parts)}},
                       deadline=time.perf_counter() + 300)
    return json.loads(comp.content), comp


def size(p: dict, axis: int) -> float:
    return extents(p)[axis]


def red(p: dict) -> bool:
    c = [int(p["color"][i:i + 2], 16) for i in (1, 3, 5)]
    return c[0] > 120 and c[0] > 1.5 * max(c[1:])


WHEELS = {"rad_vorne_links", "rad_vorne_rechts", "rad_hinten_links", "rad_hinten_rechts"}
CANDLES = {f"{k}_{i}" for k in ("kerze", "flamme") for i in range(1, 5)}
# object, wish as a user would say it, parts that may change, check(before, after) by name
CASES = [
    ("rocket", "Ey, du hast die Spitze zu spitz gemacht, die sollte rund sein.", {"nase", "antenne"},
     lambda a, b: b["nase"]["shape"] in ("dome", "sphere")),
    ("bus", "Die Räder sind zu klein.", WHEELS, lambda a, b: all(size(b[n], 0) > 1.05 * size(a[n], 0) for n in WHEELS)),
    ("bed", "Mach die Decke rot.", {"decke"}, lambda a, b: red(b["decke"])),
    ("sword", "Die Klinge soll doppelt so lang sein.", {"klinge", "klingen_spitze"},
     lambda a, b: 1.7 < size(b["klinge"], 2) / size(a["klinge"], 2) < 2.3),
    ("cake", "Nimm die Kerzen weg.", CANDLES, lambda a, b: not CANDLES & set(b)),
    ("penguin", "Der Schnabel ist zu kurz.", {"schnabel"}, lambda a, b: size(b["schnabel"], 2) > 1.1 * size(a["schnabel"], 2)),
    ("cactus", "Setz ihm einen kleinen Hut auf.", {"bluete_spitze"}, lambda a, b: len(set(b) - set(a)) >= 1),
    ("church", "Der Turm ist viel zu hoch.", {"turm", "turm_spitze", "turm_fenster"},
     lambda a, b: size(b["turm"], 2) < 0.9 * size(a["turm"], 2)),
    ("sofa", "Mach das ganze Sofa breiter.", None, lambda a, b: size(b["rahmen"], 0) > 1.1 * size(a["rahmen"], 0)),
    ("teapot", "Der Deckel soll eine runde Kuppel sein statt spitz.", {"deckel", "deckelknauf"},
     lambda a, b: b["deckel"]["shape"] in ("dome", "sphere"))]



def ratio(a: dict, b: dict, name: str, axis: int) -> float:
    return size(b[name], axis) / size(a[name], axis)


BLADES = {f"hauptrotor_blatt_{i}" for i in range(1, 5)}
SAILS = {f"fluegel_{n}" for n in ("oben", "rechts", "unten", "links")}
PETALS = {f"blatte{i}" for i in range(1, 5)}
# Written before version 2 ran for the first time, on other objects.
NEW_CASES = [
    ("castle", "Das rote Dach vom großen Turm soll blau sein.", {"donjon_dach"},
     lambda a, b: int(b["donjon_dach"]["color"][5:7], 16) > 1.3 * int(b["donjon_dach"]["color"][1:3], 16)),
    ("train", "Der Schornstein könnte ruhig höher sein.", {"schornstein"}, lambda a, b: ratio(a, b, "schornstein", 2) > 1.1),
    ("helicopter", "Mach die Rotorblätter oben kürzer.", BLADES,
     lambda a, b: all(max(extents(b[n])) < 0.95 * max(extents(a[n])) for n in BLADES)),
    ("duck", "Der Kopf ist viel zu groß für die Ente.", {"kopf"}, lambda a, b: ratio(a, b, "kopf", 0) < 0.95),
    ("guitar", "Der Hals ist zu dünn.", {"hals", "griffbrett"}, lambda a, b: ratio(a, b, "hals", 0) > 1.05 or ratio(a, b, "hals", 1) > 1.05),
    ("laptop", "Lass die Webcam weg.", {"webcam"}, lambda a, b: "webcam" not in b),
    ("windmill", "Die Flügel sollen weiß werden.", SAILS, lambda a, b: all(min(int(b[n]["color"][i:i + 2], 16) for i in (1, 3, 5)) > 225 for n in SAILS)),
    ("mailbox", "Oben drauf soll ein kleiner Vogel sitzen.", set(), lambda a, b: len(set(b) - set(a)) >= 2),
    ("flower", "Die Blütenblätter sollen größer und gelb sein.", PETALS,
     lambda a, b: all(ratio(a, b, n, 0) > 1.05 and int(b[n]["color"][3:5], 16) > 150 and int(b[n]["color"][5:7], 16) < 130 for n in PETALS)),
    ("truck", "Mach den ganzen Laster länger.", None,
     lambda a, b: max(size(b["chassis"], 0), size(b["chassis"], 1)) > 1.1 * max(size(a["chassis"], 0), size(a["chassis"], 1)))]

WINGS, SLATS = {"wing_left", "wing_right"}, {f"latte_{h}_{s}" for h in ("oben", "mitte", "unten") for s in ("links", "rechts")}
# Written before version 3 ran for the first time, on objects that no wish had used.
FRESH_CASES = [
    ("plane", "Die Flügel sind zu kurz.", WINGS, lambda a, b: all(ratio(a, b, n, 0) > 1.1 and ratio(a, b, n, 2) < 1.1 for n in WINGS)),
    ("ship", "Der Schornstein soll grün sein.", {"schornstein"},
     lambda a, b: int(b["schornstein"]["color"][3:5], 16) > 1.3 * max(int(b["schornstein"]["color"][i:i + 2], 16) for i in (1, 5))),
    ("tractor", "Die Kabine ist zu niedrig.", {"kabine"}, lambda a, b: ratio(a, b, "kabine", 2) > 1.1 and ratio(a, b, "kabine", 0) < 1.1),
    ("cat", "Der Schwanz könnte länger sein.", {"schwanz"}, lambda a, b: ratio(a, b, "schwanz", 2) > 1.1 and ratio(a, b, "schwanz", 0) < 1.1),
    ("fish", "Mach den Körper kürzer, der Fisch ist zu lang.", {"koerper"}, lambda a, b: ratio(a, b, "koerper", 1) < 0.95),
    ("hammer", "Der Hammerkopf ist viel zu klein.", {"kopf"}, lambda a, b: all(ratio(a, b, "kopf", i) > 1.1 for i in range(3))),
    ("clock", "Nimm das Pendel weg.", {"pendelstange", "pendel_scheibe"}, lambda a, b: not {"pendelstange", "pendel_scheibe"} & set(b)),
    ("bucket", "Der ganze Eimer soll höher sein.", None, lambda a, b: ratio(a, b, "eimer", 2) > 1.1 and ratio(a, b, "eimer", 0) < 1.1),
    ("fence", "Die Latten sind zu dünn.", SLATS, lambda a, b: all(max(ratio(a, b, n, 1), ratio(a, b, n, 2)) > 1.1 for n in SLATS)),
    ("streetsign", "Das Schild soll rot sein statt blau.", {"schild"}, lambda a, b: red(b["schild"]))]


def judge(before: list[dict], after: list[dict], allowed: set | None, check) -> tuple[bool, list[str]]:
    a, b = ({p["name"]: p for p in x} for x in (before, after))
    try:
        ok = bool(check(a, b))
    except KeyError:  # the part in question is gone
        ok = False
    extra = [] if allowed is None else sorted(n for n in a if n not in allowed and a[n] != b.get(n))
    return ok, extra


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3.5-9b"])
    ap.add_argument("--cases", default="all", choices=["first", "new", "fresh", "all"], help="first, new: seen while building this")
    a = ap.parse_args()
    library = json.loads(LIBRARY_FILE.read_text(encoding="utf-8"))
    cases = {"first": CASES, "new": NEW_CASES, "fresh": FRESH_CASES, "all": CASES + NEW_CASES + FRESH_CASES}[a.cases]
    cfg = load_config()
    cfg["server"]["cache_ram_mb"] = 0
    for name in a.models:
        args = server_args(gguf.inspect(MODELS[name]["path"]).to_dict(), cfg, None, CTX, False)
        good = 0
        with LlamaServer(str(LLAMA), args, HERE / f"server-revise-{name}.log") as server:
            client = ChatClient(server.base_url, server.api_key, timeout_s=300)
            for key, wish, allowed, check in cases:
                t0, before = time.perf_counter(), library[key]
                work = HERE / "work" / f"revise-{name}-{key}"
                work.mkdir(parents=True, exist_ok=True)
                try:
                    edit, comp = ask(client, before, wish)
                except (json.JSONDecodeError, RuntimeError) as exc:
                    print(f"{name:20s} {key:8s} Fehler {exc}", flush=True)
                    continue
                after = revise(before, edit)
                answer_s = time.perf_counter() - t0
                with Blender() as b:
                    for tag, parts in (("before", before), ("after", after)):
                        problems = build(b, parts)
                        b.call({"op": "render", "path": str(work / f"{tag}.png"), "size": 512, "view": "iso"}, timeout=120)
                done, extra = judge(before, after, allowed, check)
                good += done and not extra and not problems
                rec = {"model": name, "version": VERSION, "object": key, "wish": wish, "done": done, "also_changed": extra,
                       "problems": problems, "tokens": comp.output_tokens, "answer_seconds": round(answer_s, 1), "edit": edit}
                with open(HERE / "revise-results.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"{name:20s} {key:8s} {'ja  ' if done else 'NEIN'} nebenbei geändert {extra or '–'} Probleme {problems or '–'} "
                      f"{comp.output_tokens} Token {answer_s:.1f} s", flush=True)
            client.close()
        print(f"{name}: {good} von {len(cases)} sauber", flush=True)
        time.sleep(10)


if __name__ == "__main__":
    main()
