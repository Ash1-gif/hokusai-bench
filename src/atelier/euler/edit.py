"""Adapt a template to an order, and change a finished object by one sentence. Everything not named stays as it is.

Taken over from experiments/blender/blueprint.py (edit) and revise.py (version 3), where both were measured.
"""

from __future__ import annotations

import colorsys
import json

from atelier.euler.parts import _num, _pos, COMMON_EN, COMMON_FIELDS, FREE, GUIDE, SCHEMA, SIZE_FIELDS, extents, family, resized

def removable(template: list[dict]) -> list[str]:
    """Parts that carry nothing, without the first one: leaving these out cannot take the object apart."""
    carrying = {p["on"] for p in template}
    return [p["name"] for p in template[1:] if p["name"] not in carrying]


def edit_schema(template: list[dict]) -> dict:
    """The template stays: only colours, overall proportions, few small parts. With free changes (variant "edit") a 9B
    model deleted a whole church and moved a sofa apart, while the templates it left alone were the best results."""
    recolor = {"type": "object", "additionalProperties": False, "required": ["name", "color"],
               "properties": {"name": {"type": "string", "enum": [p["name"] for p in template]}, "color": COMMON_FIELDS["color"]}}
    loose = removable(template)
    remove = {"type": "array", "maxItems": MAX_REMOVE, "items": {"type": "string", "enum": loose}} if loose else {"type": "array", "maxItems": 0}
    return {"type": "object", "additionalProperties": False, "required": ["stretch", "remove", "recolor", "add"], "properties": {
        "stretch": _pos, "remove": remove, "recolor": {"type": "array", "maxItems": 30, "items": recolor},
        "add": {"type": "array", "maxItems": MAX_ADD, "items": SCHEMA["properties"]["parts"]["items"]}}}


EDIT = (
    "The list below is a finished {name}. It stays as it is, you only adapt it to the ordered object:\n"
    "- stretch: factors for width, depth and height of the whole object, from 0.5 to 2. [1, 1, 1] keeps it.\n"
    "- recolor: name of a part and its new color.\n"
    "- remove: at most 2 small parts that the ordered object does not have.\n"
    "- add: at most 4 small parts that are missing, in the same format as the list.\n"
    "Leave lists empty if the object already fits.\n")

MAX_REMOVE, MAX_ADD = 2, 4


def apply_edit(template: list[dict], edit: dict) -> list[dict]:
    """Template plus the model's changes. The limits hold here as well, in case a server ignores the schema."""
    gone = set([n for n in edit["remove"] if n in removable(template)][:MAX_REMOVE])
    parts = [dict(p) for p in template if p["name"] not in gone]
    colors = {c["name"]: c["color"] for c in edit["recolor"]}
    fx, fy, fz = (min(2.0, max(0.5, abs(float(v)) or 1.0)) for v in edit["stretch"])
    for p in parts:
        p["color"] = colors.get(p["name"], p["color"])
        flat = (fx * fy) ** 0.5
        # lying parts: their length runs along another axis of the object
        along = {"left": fx, "right": fx, "front": fy, "back": fy}.get(p.get("points", "up"), fz)
        factor = {"width": fx, "depth": fy, "height": fz, "diameter": flat if p["shape"] != "sphere" else (fx * fy * fz) ** (1 / 3),
                  "length": along, "thickness": min(flat, fz)}
        if p["shape"] in FREE:
            p.update(resized(p, (fx, fy, fz)))
        for k in SIZE_FIELDS.get(p["shape"], []):
            p[k] = float(p[k]) * factor[k]
        if p.get("shift"):
            p["shift"] = [float(v) * f for v, f in zip(p["shift"], (fx, fy, fz))]
    names = {p["name"] for p in parts}
    limit = max(max(extents(p)) for p in parts) / 2  # an added part never outgrows the object
    for p in edit["add"][:MAX_ADD]:
        if p["name"] in names or p["on"] not in names:
            continue
        shrink = min(1.0, limit / max(extents(p)))
        parts.append(resized(p, [shrink] * 3) if p["shape"] in FREE else {**p, **{k: float(p[k]) * shrink for k in SIZE_FIELDS[p["shape"]]}})
        names.add(p["name"])
    return parts


def detail_prompt(parts: list[dict], title: str, part: str) -> str:
    """Going deeper is one rule for everything: any part can carry smaller parts, and those can carry smaller ones again."""
    p = next(q for q in parts if q["name"] == part)
    size = " x ".join(f"{v:.3g}" for v in extents(p))
    on_it = [q["name"] for q in parts if q["on"] == part]
    return (f"This is a finished 3D object: {title}. The user wants more detail on one part of it: {part} ({p['shape']}, {size} metres, color {p['color']}).\n"
            f"Which small things does this part have on a real {title}? Add 3 to 5 of them. Each one sits on {part}, is clearly "
            f"smaller than {part}, and stays inside its outline. Already there: {', '.join(on_it) or 'nothing'}.\n\n"
            f"{COMMON_EN}\n{GUIDE}\nObject:\n{json.dumps({'parts': parts}, ensure_ascii=False)}")


def detail_schema(part: str) -> dict:
    """Only parts on the chosen one: small models otherwise wander off to the rest of the object."""
    kinds = [{**k, "properties": {**k["properties"], "on": {"type": "string", "enum": [part]}}} for k in SCHEMA["properties"]["parts"]["items"]["anyOf"]]
    return {"type": "object", "additionalProperties": False, "required": ["add"], "properties": {
        "add": {"type": "array", "minItems": 1, "maxItems": 5, "items": {"anyOf": kinds}}}}


def detail(parts: list[dict], part: str, add: list[dict]) -> list[dict]:
    """The object with the new small parts. Nothing that was there changes; what is too large shrinks, what hangs elsewhere is left out."""
    limit, names, out = max(extents(next(p for p in parts if p["name"] == part))) * 0.8, {p["name"] for p in parts}, list(parts)
    mine = {part}
    for p in add:
        if p["on"] not in mine:
            continue
        name, n = p["name"], 2
        while name in names:
            name, n = f"{p['name']}_{n}"[:30], n + 1
        shrink = min(1.0, limit / max(extents(p)))
        out.append({**(resize(p, [shrink] * 3) if shrink < 1 else p), "name": name})
        names.add(name)
        mine |= {p["name"], name}
    return out


FACTORS = {"type": "array", "items": _num, "minItems": 3, "maxItems": 3}
CHANGE = """The list describes a finished 3D object. The user wants a change. Answer only with what changes, every part you do not name stays exactly as it is.
Either the whole object changes its proportions:
- stretch: factors for width, depth and height of the whole object, for example [1.3, 1, 1] for wider.
Or the whole object is wrong:
- rebuild: true. Only if the user says that the object as a whole is bad or cannot be recognised, or asks for a new try, and names nothing particular to change. It is then built again from the start.
Or single parts change:
- change: name of a part and only the fields that become different:
  shape: box, sphere, cylinder, cone, torus or dome (half a ball, for rounded tips and roofs). color: hex.
  bigger: factor for the whole part. longer: factor only for its longest side. taller: factor only for its height. thicker: factor only across its longest side. 1.5 = half as much again, 0.7 = smaller.
  move [x, y, z]: metres, x negative = left, y negative = to the front, z positive = up.
  tilt: degrees by which the part swings open backwards.
- remove: names of parts that go away.
- add: new parts in the same format as the list.
If the user means several parts, for example all wheels, name each of them. Leave lists empty if nothing is needed."""


def change_schema(parts: list[dict]) -> dict:
    name = {"type": "string", "enum": [p["name"] for p in parts]}
    change = {"type": "object", "additionalProperties": False, "required": ["name"], "properties": {
        "name": name, "shape": {"type": "string", "enum": [*SIZE_FIELDS, *FREE]}, "color": COMMON_FIELDS["color"],
        "bigger": _num, "longer": _num, "taller": _num, "thicker": _num, "move": _pos, "tilt": _num}}
    return {"anyOf": [
        {"type": "object", "additionalProperties": False, "required": ["stretch"], "properties": {"stretch": FACTORS}},
        {"type": "object", "additionalProperties": False, "required": ["rebuild"], "properties": {"rebuild": {"type": "boolean", "enum": [True]}}},
        {"type": "object", "additionalProperties": False, "required": ["change", "remove", "add"], "properties": {
            "change": {"type": "array", "maxItems": 20, "items": change},
            "remove": {"type": "array", "maxItems": 20, "items": name},
            "add": {"type": "array", "maxItems": 8, "items": SCHEMA["properties"]["parts"]["items"]}}}]}


def resize(p: dict, factors: list[float], shape: str | None = None) -> dict:
    """The part with new sizes, and in a new shape if wanted: it keeps the room the old shape took."""
    if p["shape"] in FREE and shape in (None, p["shape"]):
        return resized(p, [min(10.0, max(0.1, abs(float(f)) or 1.0)) for f in factors])
    x, y, z = (e * min(10.0, max(0.1, abs(float(f)) or 1.0)) for e, f in zip(extents(p), factors))
    kind = shape or p["shape"]
    size = {"width": x, "depth": y, "height": z, "length": z, "thickness": z, "diameter": (x * y) ** 0.5}
    if kind == "sphere":
        size["diameter"] = (x * y * z) ** (1 / 3)
    kept = {k: v for k, v in p.items() if k not in size and k not in FREE.get(p["shape"], {})}
    return {**kept, "shape": kind, **{k: round(size[k], 4) for k in SIZE_FIELDS[kind]}}


def long_axis(p: dict) -> int:
    """Round shapes have their length along z, a box where it is longest."""
    e = extents(p)
    return 2 if p["shape"] not in ("box", *FREE) or e[2] >= max(e) else e.index(max(e))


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


# -- was the wish fulfilled? ----------------------------------------------------------------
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
