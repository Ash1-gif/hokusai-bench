"""Parts list to 3D object: the model names parts, sizes and what they sit on, this code builds them in Blender.

Taken over from experiments/blender/blueprint.py (version 7), where it was measured.
"""

from __future__ import annotations

from atelier.euler.blender import Blender

SHAPES = {"box": "cube", "sphere": "sphere", "cylinder": "cylinder", "cone": "cone", "torus": "torus", "dome": "sphere"}
SIDES = ["top", "bottom", "front", "back", "left", "right"]
_num = {"type": "number"}
_pos = {"type": "array", "items": _num, "minItems": 3, "maxItems": 3}
COMMON_FIELDS = {
    "color": {"type": "string", "pattern": "^#[0-9a-f]{6}$"}, "on": {"type": "string", "maxLength": 30},
    "side": {"type": "string", "enum": SIDES}, "shift": _pos,
    "points": {"type": "string", "enum": ["up", "front", "back", "left", "right"]},
    "open_top": {"type": "boolean"}, "tilt": _num}
SIZE_FIELDS = {"sphere": ["diameter"], "cylinder": ["diameter", "length"], "cone": ["diameter", "length"],
               "torus": ["diameter", "thickness"], "box": ["width", "depth", "height"],
               "dome": ["diameter", "length"]}
OPTIONAL = ["shift", "points", "open_top", "tilt"]
DEFAULTS = {"shift": [0, 0, 0], "points": "up", "open_top": False, "tilt": 0}


def _part(shape: str) -> dict:
    size = SIZE_FIELDS[shape]
    props = {"name": {"type": "string", "maxLength": 30}, "shape": {"type": "string", "enum": [shape]}, **{k: _num for k in size}, **COMMON_FIELDS}
    return {"type": "object", "additionalProperties": False, "properties": props,
            "required": [k for k in props if k not in OPTIONAL]}


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["parts"], "properties": {"parts": {
    "type": "array", "minItems": 1, "maxItems": 30, "items": {"anyOf": [_part(k) for k in SIZE_FIELDS if k != "dome"]}}}}
EXAMPLE = {"parts": [
    {"name": "kanne", "shape": "cylinder", "diameter": 0.3, "length": 0.3, "color": "#3a7d44", "on": "ground", "side": "top",
     "open_top": True},
    {"name": "rohr", "shape": "cylinder", "diameter": 0.05, "length": 0.3, "color": "#3a7d44", "on": "kanne",
     "side": "right", "shift": [0, 0, 0.05], "points": "right"},
    {"name": "brause", "shape": "sphere", "diameter": 0.1, "color": "#c9a227", "on": "rohr", "side": "right"},
    {"name": "griff", "shape": "box", "width": 0.04, "depth": 0.04, "height": 0.25, "color": "#1f4d2b", "on": "kanne",
     "side": "left"},
    {"name": "niete_links", "shape": "sphere", "diameter": 0.03, "color": "#d9d9d9", "on": "kanne", "side": "front",
     "shift": [-0.07, 0, 0.08]},
    {"name": "niete_rechts", "shape": "sphere", "diameter": 0.03, "color": "#d9d9d9", "on": "kanne", "side": "front",
     "shift": [0.07, 0, 0.08]},
    {"name": "stutzen", "shape": "cone", "diameter": 0.06, "length": 0.1, "color": "#c9a227", "on": "kanne",
     "side": "front", "shift": [0, 0, -0.05], "points": "front"}]}
MORE_EXAMPLES = [
    ("Roboter", "robot", {"parts": [
        {"name": "rumpf", "shape": "box", "width": 0.4, "depth": 0.25, "height": 0.5, "color": "#7f8c8d",
         "on": "ground", "side": "top"},
        {"name": "bein_links", "shape": "box", "width": 0.12, "depth": 0.15, "height": 0.4, "color": "#2c3e50",
         "on": "rumpf", "side": "bottom", "shift": [-0.1, 0, 0]},
        {"name": "bein_rechts", "shape": "box", "width": 0.12, "depth": 0.15, "height": 0.4, "color": "#2c3e50",
         "on": "rumpf", "side": "bottom", "shift": [0.1, 0, 0]},
        {"name": "arm_links", "shape": "cylinder", "diameter": 0.09, "length": 0.45, "color": "#2c3e50",
         "on": "rumpf", "side": "left"},
        {"name": "arm_rechts", "shape": "cylinder", "diameter": 0.09, "length": 0.45, "color": "#2c3e50",
         "on": "rumpf", "side": "right"},
        {"name": "kopf", "shape": "box", "width": 0.28, "depth": 0.22, "height": 0.22, "color": "#bdc3c7",
         "on": "rumpf", "side": "top"},
        {"name": "auge_links", "shape": "sphere", "diameter": 0.05, "color": "#e74c3c", "on": "kopf", "side": "front",
         "shift": [-0.06, 0, 0.03]},
        {"name": "auge_rechts", "shape": "sphere", "diameter": 0.05, "color": "#e74c3c", "on": "kopf", "side": "front",
         "shift": [0.06, 0, 0.03]},
        {"name": "antenne", "shape": "cone", "diameter": 0.04, "length": 0.15, "color": "#e74c3c", "on": "kopf",
         "side": "top"}]}),
    ("Segelboot", "sailing boat", {"parts": [
        {"name": "rumpf", "shape": "box", "width": 1.4, "depth": 0.5, "height": 0.25, "color": "#8e4b23",
         "on": "ground", "side": "top"},
        {"name": "bug", "shape": "cone", "diameter": 0.25, "length": 0.35, "color": "#8e4b23", "on": "rumpf",
         "side": "right", "points": "right"},
        {"name": "mast", "shape": "cylinder", "diameter": 0.05, "length": 1.5, "color": "#d2a679", "on": "rumpf",
         "side": "top"},
        {"name": "segel", "shape": "box", "width": 0.6, "depth": 0.02, "height": 1.0, "color": "#f5f5f0", "on": "mast",
         "side": "left", "shift": [0, 0, 0.1]},
        {"name": "wimpel", "shape": "box", "width": 0.2, "depth": 0.02, "height": 0.1, "color": "#c0392b", "on": "mast",
         "side": "right", "shift": [0, 0, 0.68]}]})]


def extents(p: dict) -> tuple[float, float, float]:
    """Size along the shape's own axes, clamped to something buildable."""
    dia = p.get("diameter", 0.1)
    raw = {"box": (p.get("width"), p.get("depth"), p.get("height")), "sphere": (dia, dia, dia),
           "torus": (dia, dia, p.get("thickness"))}.get(p["shape"], (dia, dia, p.get("length")))
    return tuple(min(20.0, max(0.01, abs(float(v or 0.1)))) for v in raw)


COMMON_EN = "Coordinates: metres, the ground is z = 0, -y points to the front, +z up. Nothing may float."
HINGE = """
import math
from mathutils import Matrix, Vector
names = {names!r}
o, on = bpy.data.objects[names[0]], bpy.data.objects.get({on!r})
box = lambda x: [x.matrix_world @ Vector(c) for c in x.bound_box]
pts = box(o)
p = Vector((0, max(v.y for v in pts), min(v.z for v in pts)))
to = p.copy()
if on:  # the hinge edge stays on the part it belongs to, otherwise an open lid hangs in the air
    t = box(on)
    to.y = min(max(p.y, min(v.y for v in t)), max(v.y for v in t))
    top = max(v.z for v in t)
    to.z = top if {side!r} == 'back' else min(max(p.z, min(v.z for v in t)), top)
turn = Matrix.Translation(to) @ Matrix.Rotation(math.radians(-{deg}), 4, 'X') @ Matrix.Translation(-p)
for n in names:
    x = bpy.data.objects.get(n)
    if x: x.matrix_world = turn @ x.matrix_world
bpy.context.view_layer.update()
"""
DOME = """
import bmesh
o = bpy.data.objects[{name!r}]
m = bmesh.new()
m.from_mesh(o.data)
cut = bmesh.ops.bisect_plane(m, geom=m.verts[:] + m.edges[:] + m.faces[:], plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_inner=True)
bmesh.ops.contextual_create(m, geom=[e for e in cut['geom_cut'] if isinstance(e, bmesh.types.BMEdge)])
m.to_mesh(o.data)
m.free()
o.data.update()
bpy.context.view_layer.update()
"""
GUIDE = (
    "Describe the object as a parts list in JSON. A program builds it and sets the parts in contact, you do not calculate positions. Fields per part:\n"
    "- name: unique. shape: box, sphere, cylinder, cone or torus. color: hex.\n"
    "- Sizes in metres: box has width (x), depth (y), height (z). sphere has diameter. cylinder and cone have diameter and length. torus has diameter and thickness.\n"
    "- on: name of the part it is attached to, or ground. side: the side of that part it touches, front = the front.\n"
    "Only if needed:\n"
    "- shift [x, y, z]: distance from the middle of that side in metres, x negative = left, z positive = higher.\n"
    "- points: where the tip or axis points, for example front. Without points the part stands upright.\n"
    "- open_top: true makes this part a container that is open at the top. No separate part for the hole.\n"
    "- tilt: degrees by which the part swings open backwards at its lower back edge, for open lids for example 70.\n"
    "Name every visible part once, usually 5 to 20 parts are enough. Keep the proportions right. Example for a watering can:\n")

GROUND = """
from mathutils import Vector
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
low = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
for o in objs: o.matrix_world.translation.z -= low
bpy.context.view_layer.update()
"""


def check(parts: list[dict]) -> tuple[list[dict], list[str]]:
    """Order the parts so that every target exists first. Returns (buildable parts, problems)."""
    problems, names = [], [p["name"] for p in parts]
    for n in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"Der Name '{n}' kommt mehrfach vor. Jedes Teil braucht einen eigenen Namen.")
    seen: dict[str, dict] = {}
    todo = []
    for p in parts:
        if p["name"] not in seen and p["name"] != "ground":
            seen[p["name"]] = p
            todo.append(p)
        if p["on"] != "ground" and p["on"] not in names:
            problems.append(f"'{p['name']}' sitzt an '{p['on']}', dieses Teil gibt es nicht. Vorhanden: {', '.join(names)}.")
    places: dict[tuple, list[str]] = {}
    for p in todo:
        spot = (p["on"], p.get("side"), *(round(float(v), 2) for v in p.get("shift") or [0, 0, 0]))
        places.setdefault(spot, []).append(p["name"])
    for spot, same in places.items():
        if len(same) > 2 and spot[0] != "ground":
            problems.append(f"{', '.join(same[:4])} sitzen an genau derselben Stelle. Gib ihnen verschiedene shift-Werte "
                            "oder lass doppelte Teile weg.")
    order, done = [], {"ground"}
    while ready := [p for p in todo if p["on"] in done]:
        order += ready
        done |= {p["name"] for p in ready}
        todo = [p for p in todo if p["name"] not in done]
    loop = [p["name"] for p in todo if p["on"] in names]
    if loop:
        problems.append(f"Kein Weg zum Boden: {', '.join(loop)}. Mindestens ein Teil braucht on = ground.")
    return order, problems


def family(name: str, parts: list[dict]) -> list[str]:
    """The part and everything attached to it, directly or through other parts (parts come in building order)."""
    names = [name]
    for p in parts:
        if p["on"] in names and p["name"] not in names:
            names.append(p["name"])
    return names


SEGMENTS = {1: 8, 2: 20, 3: 32, 4: 48}  # Ripple, Wave, Surge, The Great Wave: how round the shapes are


def build(b: Blender, parts: list[dict], level: int = 3) -> list[str]:
    """Build the parts in a fresh scene. Returns what went wrong, in words the model can act on."""
    b.call({"op": "reset"})
    order, problems = check([{**DEFAULTS, **p} for p in parts])

    def tool(op: str, /, **a) -> dict:
        return b.call({"op": "tool", "name": op, "args": a})

    built = []
    for p in order:
        w, d, h = extents(p)
        rot = {"front": [90, 0, 0], "back": [-90, 0, 0], "left": [0, -90, 0], "right": [0, 90, 0]}.get(p["points"], [0, 0, 0])
        r = tool("add_shape", kind=SHAPES[p["shape"]], name=p["name"], size=[w, d, 2 * h if p["shape"] == "dome" else h], rotation=rot,
                 segments=SEGMENTS[level],
                 color=p["color"])
        if "error" in r:
            problems.append(f"'{p['name']}': {r['error']}")
            continue
        if p["shape"] == "dome":  # half a ball
            b.call({"op": "exec", "code": DOME.format(name=p["name"])})
        shift = [float(v) for v in p["shift"]]
        for _ in range(8):  # beside the surface: move towards the middle until it touches
            r = tool("place", name=p["name"], target=p["on"], side=p["side"], offset=shift)
            if "error" not in r:
                break
            shift = [v * 0.75 for v in shift]
        if "error" in r:
            problems.append(f"'{p['name']}' ließ sich nicht an '{p['on']}' setzen.")
        built.append((p, w, d, h))
    for p, w, d, h in built:  # after placing: a lid must rest on the rim, not fall into the hollow
        if p["open_top"] and p["points"] == "up":
            c = next(o for o in b.call({"op": "scene"})["objects"] if o["name"] == p["name"])["center"]
            wall = 0.12 * min(w, d)
            tool("add_shape", kind=SHAPES[p["shape"]], name="__cut", size=[w - 2 * wall, d - 2 * wall, h], segments=SEGMENTS[level],
                 location=[c[0], c[1], c[2] + wall])
            tool("boolean", target=p["name"], cutter="__cut")
    for p, *_ in built:
        if abs(p["tilt"]) >= 1:
            b.call({"op": "exec", "code": HINGE.format(names=family(p["name"], order), on=p["on"], side=p["side"], deg=min(120.0, abs(float(p["tilt"]))))})
    if built:
        b.call({"op": "exec", "code": GROUND})
    return problems
