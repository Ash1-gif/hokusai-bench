"""Parts list to 3D object: the model names parts, sizes and what they sit on, this code builds them in Blender.

Taken over from experiments/blender/blueprint.py (version 7), where it was measured.
"""

from __future__ import annotations

import json
import math

from atelier.euler.blender import Blender

SHAPES = {"box": "cube", "sphere": "sphere", "cylinder": "cylinder", "cone": "cone", "torus": "torus", "dome": "sphere"}
SIDES = ["top", "bottom", "front", "back", "left", "right", "end", "middle"]
_num = {"type": "number"}
_pos = {"type": "array", "items": _num, "minItems": 3, "maxItems": 3}
COMMON_FIELDS = {
    "color": {"type": "string", "pattern": "^#[0-9a-f]{6}$"}, "on": {"type": "string", "maxLength": 30},
    "side": {"type": "string", "enum": SIDES}, "shift": _pos,
    "points": {"type": "string", "enum": ["up", "front", "back", "left", "right"]},
    "open_top": {"type": "boolean"}, "tilt": _num, "mirror": {"type": "boolean"}, "around": {"type": "integer", "minimum": 1, "maximum": 24}}
SIZE_FIELDS = {"sphere": ["diameter"], "cylinder": ["diameter", "length"], "cone": ["diameter", "length"],
               "torus": ["diameter", "thickness"], "box": ["width", "depth", "height"],
               "dome": ["diameter", "length"]}
OPTIONAL = ["shift", "points", "open_top", "tilt", "mirror", "around", "end_thickness", "round"]
DEFAULTS = {"shift": [0, 0, 0], "points": "up", "open_top": False, "tilt": 0, "mirror": False, "around": 1}
_pair = {"type": "array", "items": _num, "minItems": 2, "maxItems": 2}
# Shapes with their own points. Together with mirror and around they reach what balls and boxes cannot: bowls, horns, cloth, stars.
FREE = {"turned": {"profile": {"type": "array", "items": _pair, "minItems": 2, "maxItems": 12}, "round": {"type": "boolean"}},
        "tube": {"path": {"type": "array", "items": _pos, "minItems": 2, "maxItems": 9}, "thickness": _num, "end_thickness": _num},
        "plate": {"outline": {"type": "array", "items": _pair, "minItems": 3, "maxItems": 16}, "depth": _num, "round": {"type": "boolean"}}}


def _part(shape: str) -> dict:
    size = FREE.get(shape) or {k: _num for k in SIZE_FIELDS[shape]}
    common = {k: v for k, v in COMMON_FIELDS.items() if shape not in FREE or k not in ("open_top", "points" if shape != "turned" else "")}
    props = {"name": {"type": "string", "maxLength": 30}, "shape": {"type": "string", "enum": [shape]}, **size, **common}
    return {"type": "object", "additionalProperties": False, "properties": props,
            "required": [k for k in props if k not in OPTIONAL]}


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["parts"], "properties": {"parts": {
    "type": "array", "minItems": 1, "maxItems": 30, "items": {"anyOf": [_part(k) for k in [*(k for k in SIZE_FIELDS if k != "dome"), *FREE]]}}}}
EXAMPLES = [("kettle", {"parts": [
    {"name": "pot", "shape": "turned", "profile": [[0.1, 0], [0.16, 0.03], [0.18, 0.12], [0.13, 0.22], [0.06, 0.25]], "round": True,
     "color": "#b5482f", "on": "ground", "side": "top"},
    {"name": "spout", "shape": "tube", "path": [[0, 0, 0], [0.09, 0, 0.03], [0.14, 0, 0.13]], "thickness": 0.05, "end_thickness": 0.025,
     "color": "#b5482f", "on": "pot", "side": "right"},
    {"name": "handle", "shape": "tube", "path": [[0, 0, 0], [-0.1, 0, 0.03], [-0.1, 0, -0.09], [0, 0, -0.12]], "thickness": 0.025,
     "color": "#333333", "on": "pot", "side": "left", "shift": [0, 0, 0.05]},
    {"name": "knob", "shape": "sphere", "diameter": 0.05, "color": "#333333", "on": "pot", "side": "top"}]}),
    ("robot", {"parts": [
    {"name": "body", "shape": "box", "width": 0.4, "depth": 0.25, "height": 0.5, "color": "#7f8c8d", "on": "ground", "side": "top"},
    {"name": "leg", "shape": "box", "width": 0.12, "depth": 0.15, "height": 0.4, "color": "#2c3e50", "on": "body", "side": "bottom",
     "shift": [0.1, 0, 0], "mirror": True},
    {"name": "arm", "shape": "tube", "path": [[0, 0, 0], [0.14, 0, -0.06], [0.14, -0.08, -0.25]], "thickness": 0.09, "color": "#2c3e50",
     "on": "body", "side": "right", "shift": [0, 0, 0.15], "mirror": True},
    {"name": "hand", "shape": "sphere", "diameter": 0.12, "color": "#e74c3c", "on": "arm", "side": "end"},
    {"name": "head", "shape": "box", "width": 0.28, "depth": 0.22, "height": 0.22, "color": "#bdc3c7", "on": "body", "side": "top"},
    {"name": "eye", "shape": "sphere", "diameter": 0.05, "color": "#e74c3c", "on": "head", "side": "front", "shift": [0.06, 0, 0.03],
     "mirror": True},
    {"name": "antenna", "shape": "cone", "diameter": 0.04, "length": 0.15, "color": "#e74c3c", "on": "head", "side": "top"}]}),
    ("daisy in a pot", {"parts": [
    {"name": "pot", "shape": "turned", "profile": [[0.08, 0], [0.12, 0.16], [0.13, 0.16], [0.13, 0.19], [0.1, 0.19], [0.09, 0.12], [0, 0.12]],
     "color": "#b0603a", "on": "ground", "side": "top"},
    {"name": "stem", "shape": "tube", "path": [[0, 0, 0], [0.02, 0, 0.2], [0, 0, 0.4]], "thickness": 0.02, "color": "#3f8f3f", "on": "pot",
     "side": "top"},
    {"name": "leaf", "shape": "plate", "outline": [[0, 0], [0.08, 0.05], [0.16, 0.04], [0.08, -0.02]], "depth": 0.008, "round": True,
     "color": "#3f8f3f", "on": "stem", "side": "right", "mirror": True},
    {"name": "middle", "shape": "sphere", "diameter": 0.09, "color": "#e8b923", "on": "stem", "side": "end"},
    {"name": "petal", "shape": "sphere", "diameter": 0.07, "color": "#f4f1e6", "on": "middle", "side": "right", "around": 8}]})]


def extents(p: dict) -> tuple[float, float, float]:
    """Size along the shape's own axes, clamped to something buildable."""
    if p["shape"] in FREE:
        if p["shape"] == "turned":
            r, z = max(abs(v[0]) for v in p["profile"]), [v[1] for v in p["profile"]]
            raw = (2 * r, 2 * r, max(z) - min(z))
        elif p["shape"] == "tube":
            raw = tuple(max(c) - min(c) + max(p["thickness"], p.get("end_thickness") or 0) for c in zip(*p["path"]))
        else:
            x, z = zip(*p["outline"])
            raw = (max(x) - min(x), p["depth"], max(z) - min(z))
        return tuple(min(20.0, max(0.01, float(v))) for v in raw)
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
    "Describe the object as a parts list in JSON. A program builds it and sets the parts in contact, you do not calculate positions. Think first which shape fits each part best.\n"
    "Fields per part: name (unique), shape, color (hex), sizes in metres, on (name of the part it is attached to, or ground), side (the side of that part it touches: top, bottom, left, right, front, back, end for the tip of a tube, or middle to sit around it or inside it like a belt, a hoop or a ring).\n"
    "Shapes:\n"
    "- box: width (x), depth (y), height (z). sphere: diameter. cylinder, cone: diameter, length. torus: diameter, thickness.\n"
    "- turned: anything round like on a potter's wheel or lathe: bowls, bottles, cups, hats, lampshades, wheels. profile: [radius, height] from the bottom outside up, and back down inside if it is hollow. round: true for soft curves.\n"
    "- tube: anything long, bent or tapering: handles, horns, tails, arms, branches, wires, bananas. path: points [x, y, z] from where it is attached, thickness, end_thickness if it gets thinner. Last point = first point makes a ring.\n"
    "- plate: anything flat with an own outline: cloth, leaves, stars, wings, signs, blades. outline: points [x, z] seen from the front, depth: how thick. round: true for soft outlines.\n"
    "Only if needed:\n"
    "- shift [x, y, z]: distance from the middle of that side in metres, x negative = left, y negative = front, z positive = higher.\n"
    "- mirror: true for pairs. Describe the right one, the left one is made for you, with everything attached to it.\n"
    "- around: number of equal parts in a circle around the part it is attached to, for petals, spokes, legs of a stool. Describe one.\n"
    "- Equal groups around something, like trees around a pond: describe one group, the front one. Its main part is on ground with around: 4 and a shift y negative that keeps it clear of the middle. Everything attached to it is copied too. What faces away from the middle goes on its front side.\n"
    "- points: where the tip or axis points. Without points the part stands upright. A vehicle faces front, so its wheels point right: describe one front wheel and one rear wheel on the right side with shift y negative and positive, both with mirror.\n"
    "- open_top: true makes a box or cylinder a container that is open at the top. tilt: degrees by which a lid swings open backwards.\n"
    "Describe every visible part, equal ones only once with mirror or around, usually 5 to 20 parts are enough. Keep the proportions right.\n")


def order_text(order: str) -> str:
    """The whole request for an object built freely."""
    shown = "".join(f"\nExample {n}:\n{json.dumps(ex)}" for n, ex in EXAMPLES)
    return f"{order}\n\n{COMMON_EN}\n\n{GUIDE}{shown}\n\n{order}"


GROUND = """
from mathutils import Vector
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
low = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
for o in objs: o.matrix_world.translation.z -= low
bpy.context.view_layer.update()
"""


# Which parts hang in the air? Measured on the finished meshes: whatever has no contact, directly or through others, to a
# part that really stands on the ground. Such a group moves until it touches: towards the part it belongs to if that is
# about as near, otherwise the shortest way. Rings around something stay.
TOUCH = """
import json
from mathutils.bvhtree import BVHTree
base, free, on = set({base!r}), set({free!r}), {on!r}
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.data.polygons]
label = lambda o: o.get('part') or o.name
def scan(o):
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    lo, hi = [min(v[i] for v in vs) for i in range(3)], [max(v[i] for v in vs) for i in range(3)]
    return [vs, BVHTree.FromPolygons(vs, [p.vertices[:] for p in o.data.polygons]), lo, hi]
S = [scan(o) for o in objs]
size = math.dist([min(s[2][i] for s in S) for i in range(3)], [max(s[3][i] for s in S) for i in range(3)]) if S else 1
tol = 0.006 * size
def gap(a, b, limit):
    # shortest way from a to b as (length, vector), None if longer than limit; 0 when they cross or one is inside the other
    if any(a[2][i] - b[3][i] > limit or b[2][i] - a[3][i] > limit for i in range(3)): return None
    if a[1].overlap(b[1]): return 0.0, Vector()
    best = None
    for vs, tree, sign in ((a[0], b[1], 1), (b[0], a[1], -1)):
        for v in vs:
            at, n, _, d = tree.find_nearest(v, limit if best is None else best[0])
            if at is None: continue
            if (v - at).dot(n) < 0: return 0.0, Vector()
            if best is None or d < best[0]: best = d, (at - v) * sign
            if d == 0: return best
    return best
n = len(objs)
near = [[] for _ in objs]
for i in range(n):
    for j in range(i):
        if gap(S[i], S[j], tol): near[i].append(j); near[j].append(i)
def group(i):
    out, todo = {{i}}, [i]
    while todo:
        for k in near[todo.pop()]:
            if k not in out: out.add(k); todo.append(k)
    return out
held = set()
for i in range(n):
    if label(objs[i]) in base and S[i][2][2] <= tol and i not in held: held |= group(i)
loose, seen = [], set(held)
for i in range(n):
    if i not in seen:
        g = group(i); seen |= g; loose.append(g)
moved, left = [], []
while loose and held:
    ways = []
    for g in loose:
        inside, best = {{label(objs[i]) for i in g}}, None
        for i in g:
            for j in held:
                r = gap(S[i], S[j], best[0] if best else 1e9)
                if r and (best is None or r[0] < best[0]): best = r
        mine = [r for i in g for j in held if on.get(label(objs[i])) not in inside and on.get(label(objs[i])) == label(objs[j])
                and (r := gap(S[i], S[j], best[0] * 1.5))] if best else []
        best = min(mine, key=lambda r: r[0], default=best)
        low = min(S[i][2][2] for i in g)
        if inside & base and low > 0 and (best is None or low <= best[0]):  # a chair with short legs goes down, not to the table
            best = (low, Vector((0, 0, -low)))
        ways.append(best)
    k = min(range(len(loose)), key=lambda q: ways[q][0] if ways[q] else 1e9)
    g, way = loose.pop(k), ways[k]
    names = sorted({{label(objs[i]) for i in g}})
    if way and not all(x in free for x in names):
        step = way[1] + (way[1].normalized() * 0.5 * tol if way[0] > 0 else Vector())
        for i in g: objs[i].matrix_world.translation += step
        bpy.context.view_layer.update()
        for i in g: S[i] = scan(objs[i])
        moved.append([names, round(way[0] / size, 3)])
    held |= g
print(json.dumps({{"moved": moved}}))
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
        if p["shape"] != "tube":  # several tubes may start at one point, like the frame of a bicycle
            places.setdefault(spot, []).append(p["name"])
    for spot, same in places.items():
        a, b = (next(p for p in todo if p["name"] == n) for n in (same[0], same[-1]))
        near = all(abs(float(x) - float(y)) < 0.002 for x, y in zip(a.get("shift") or [0] * 3, b.get("shift") or [0] * 3))
        twins = len(same) == 2 and near and a["shape"] == b["shape"] and all(abs(x - y) <= 0.15 * max(x, y) for x, y in zip(extents(a), extents(b)))
        if (len(same) > 2 or twins) and spot[0] != "ground":  # twins: the front wheel inside the rear wheel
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


def resized(p: dict, f: tuple[float, float, float] | list[float]) -> dict:
    """A free shape stretched along x, y and z."""
    r3 = lambda v: round(float(v), 4)
    if p["shape"] == "turned":
        flat = (f[0] * f[1]) ** 0.5
        return {**p, "profile": [[r3(r * flat), r3(z * f[2])] for r, z in p["profile"]]}
    if p["shape"] == "plate":
        return {**p, "outline": [[r3(x * f[0]), r3(z * f[2])] for x, z in p["outline"]], "depth": r3(p["depth"] * f[1])}
    thick = min(f) if len({round(v, 3) for v in f}) > 1 else f[0]
    q = {**p, "path": [[r3(v * k) for v, k in zip(pt, f)] for pt in p["path"]], "thickness": r3(p["thickness"] * thick)}
    return {**q, "end_thickness": r3(p["end_thickness"] * thick)} if p.get("end_thickness") else q


def spread(b: Blender, names: list[str], around: int) -> None:
    """Equal groups on the ground, planned without a distance, would all stand in one spot: four chairs inside each other under
    the table. Move the first one to the front, clear of what stands in the middle and of its neighbours."""
    objs = b.call({"op": "scene"})["objects"]

    def box(group: list[dict]) -> tuple[list[float], list[float]]:
        return [min(o["bbox_min"][i] for o in group) for i in range(2)], [max(o["bbox_max"][i] for o in group) for i in range(2)]
    mine, rest = [o for o in objs if o["name"] in names], [o for o in objs if o["name"] not in names]
    if not mine:
        return
    lo, hi = box(mine)
    wide, deep = hi[0] - lo[0], hi[1] - lo[1]
    if math.hypot((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2) > 0.1 * max(wide, deep):
        return  # a distance was planned
    middle = [o for o in rest if all(o["bbox_min"][i] < 0 < o["bbox_max"][i] for i in range(2))]
    if not middle and max(wide, deep) > 1.5 * min(wide, deep):
        return  # long parts crossing in the middle, like the logs of a fire
    clear = 0.0
    if middle:
        a, z = box(middle)
        half = [max(-a[i], z[i]) for i in range(2)]
        clear = max(half) if around <= 4 else math.hypot(*half)
    beside = (wide / 2) / math.tan(math.pi / around) if around > 2 else 0.0
    way = max(clear, beside) + 0.65 * deep
    b.call({"op": "exec", "code": f"for n in {names!r}: bpy.data.objects[n].matrix_world.translation.y -= {way!r}\nbpy.context.view_layer.update()"})


def build(b: Blender, parts: list[dict], level: int = 3, moved: list | None = None) -> list[str]:
    """Build the parts in a fresh scene. Returns what went wrong, in words the model can act on.
    moved collects the groups that hung in the air and were set in contact, with the gap as a share of the whole object."""
    b.call({"op": "reset"})
    order, problems = check([{**DEFAULTS, **p} for p in parts])

    def tool(op: str, /, **a) -> dict:
        return b.call({"op": "tool", "name": op, "args": a})

    built = []
    for p in order:
        w, d, h = extents(p)
        rot = {"front": [90, 0, 0], "back": [-90, 0, 0], "left": [0, -90, 0], "right": [0, 90, 0]}.get(p["points"], [0, 0, 0])
        look = {"name": p["name"], "color": p["color"], "segments": SEGMENTS[level]}
        if p["shape"] in FREE:
            r = tool("add_free", kind=p["shape"], rotation=rot, **look, **{k: p[k] for k in FREE[p["shape"]] if k in p})
        else:
            r = tool("add_shape", kind=SHAPES[p["shape"]], size=[w, d, 2 * h if p["shape"] == "dome" else h], rotation=rot, **look)
        if "error" in r:
            problems.append(f"'{p['name']}': {r['error']}")
            continue
        if p["shape"] == "dome":  # half a ball
            b.call({"op": "exec", "code": DOME.format(name=p["name"])})
        shift = [float(v) for v in p["shift"]]
        where = "start_at" if p["shape"] == "tube" and p["on"] != "ground" else "place"
        for turn in range(8):  # beside the surface: move towards the middle until it touches
            r = tool(where, name=p["name"], target=p["on"], side=p["side"], offset=shift if turn < 7 else p["shift"], nearest=turn == 7)
            if "error" not in r:
                break
            if turn == 0 and where == "place" and p["side"] in ("front", "back", "left", "right"):
                r = tool("beside", name=p["name"], target=p["on"], side=p["side"], offset=shift)
                if "error" not in r:
                    break
            shift = [v * 0.75 for v in shift]
        if "error" in r:
            problems.append(f"'{p['name']}' ließ sich nicht an '{p['on']}' setzen.")
        built.append((p, w, d, h))
    for p, w, d, h in built:  # after placing: a lid must rest on the rim, not fall into the hollow
        if p["open_top"] and p["points"] == "up" and p["shape"] not in FREE:
            c = next(o for o in b.call({"op": "scene"})["objects"] if o["name"] == p["name"])["center"]
            wall = 0.12 * min(w, d)
            tool("add_shape", kind=SHAPES[p["shape"]], name="__cut", size=[w - 2 * wall, d - 2 * wall, h], segments=SEGMENTS[level],
                 location=[c[0], c[1], c[2] + wall])
            tool("boolean", target=p["name"], cutter="__cut")
    for p, *_ in built:
        if abs(p["tilt"]) >= 1:
            b.call({"op": "exec", "code": HINGE.format(names=family(p["name"], order), on=p["on"], side=p["side"], deg=min(120.0, abs(float(p["tilt"]))))})
    groups = {p["name"]: [p["name"]] for p, *_ in built}
    for p, *_ in reversed(built):  # leaves first: a mirrored arm takes its mirrored fingers along
        around = min(24, max(1, int(p["around"])))
        if around > 1 and p["on"] == "ground":
            spread(b, [o for m in family(p["name"], order) for o in groups.get(m, [])], around)
        for mirror, n in ((bool(p["mirror"]), 1), (False, around)):
            if mirror or n > 1:
                names = [o for m in family(p["name"], order) for o in groups.get(m, [])]
                r = tool("copies", names=names, on=None if p["on"] == "ground" else p["on"], mirror=mirror, around=n)
                groups[p["name"]] += r.get("names", [])
    if built:
        around = {p["name"] for p, *_ in built if p["side"] == "middle"}
        r = b.call({"op": "exec", "code": TOUCH.format(base=[p["name"] for p, *_ in built if p["on"] == "ground"], free=sorted(around), on={p["name"]: p["on"] for p, *_ in built})}, timeout=60)
        if "error" in r:
            problems.append(f"Kontakt nicht prüfbar: {r['error']}")
        elif moved is not None:
            moved += json.loads(r["stdout"].strip().splitlines()[-1])["moved"]
        b.call({"op": "exec", "code": GROUND})
    return problems
