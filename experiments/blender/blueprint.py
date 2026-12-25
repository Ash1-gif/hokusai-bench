"""Light mode experiment: the model writes one parts list, our code builds it (no tool loop).

A small model answers once with JSON that a grammar keeps valid. The code orders the parts, sets them in
contact, cuts hollows, tilts lids and puts the result on the ground. Problems go back as plain text once.

Usage: .venv/bin/python experiments/blender/blueprint.py --models qwen3-4b phi-4-mini --reps 5
Writes experiments/blender/blueprint-results.jsonl and folders under experiments/blender/work/.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

import motifs
from grade import GRADERS
from host import Blender
from run import BLENDER_MB, COMMON, HERE, LLAMA, MODELS, TASKS

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.detect import gguf, system
from atelier.runner import ram_need_mb
from atelier.server import LlamaServer, server_args

# 2: height is the length along `points` (models read it that way: a nose of 0.1 x 0.1 x 0.4 pointing front),
#    and shift, points, hollow and tilt may be left out, which shortens the answer.
# 3: parts in exactly the same place are reported (a model looped and stacked 40 equal boards), at most 30 parts,
#    and the guide says when to use hollow and tilt.
# 4: each shape has its own size fields. With width, depth and height for all, a 4B model took width as the radius
#    and made every ball twice as high as wide. open_top replaces hollow, which it took for a part of its own.
# 5: the example also shows a pair on the front (a 4B model copies the example's sides), two parts in one place are
#    built without asking again, and the second question is only asked if it can change something.
# 6: a tilted part takes the parts attached to it along (lamps fell apart), and --plan and --lang en as variants.
# 7: the hinge edge of a tilted part stays on its target (open lids hung in the air), the guide says that a part
#    stands upright unless points is set, small objects fill the picture, and --examples 3 as a variant.
VERSION = 7
CTX = 8192  # one short answer: far less memory than the tool loop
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
               "dome": ["diameter", "length"]}  # dome: only in revise.py so far, the schema below leaves it out
OPTIONAL = ["shift", "points", "open_top", "tilt"]
DEFAULTS = {"shift": [0, 0, 0], "points": "up", "open_top": False, "tilt": 0}


def _part(shape: str) -> dict:
    size = SIZE_FIELDS[shape]
    props = {"name": {"type": "string", "maxLength": 30}, "shape": {"type": "string", "enum": [shape]}, **{k: _num for k in size}, **COMMON_FIELDS}
    return {"type": "object", "additionalProperties": False, "properties": props,
            "required": [k for k in props if k not in OPTIONAL]}


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["parts"], "properties": {"parts": {
    "type": "array", "minItems": 1, "maxItems": 30, "items": {"anyOf": [_part(k) for k in SIZE_FIELDS if k != "dome"]}}}}
PLAN_SCHEMA = {**SCHEMA, "required": ["plan", "parts"], "properties": {"plan": {"type": "string", "maxLength": 500}, **SCHEMA["properties"]}}
# The example (a watering can) is neither a development nor a test task.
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


# Two more examples, also outside the development and test tasks. They show other sides, shapes and proportions, so
# that a small model does not copy the watering can.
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
PLAN_EXAMPLE = {"de": "Erkennbar an: offener Behälter, langes Rohr mit Brause, Griff gegenüber. Größe: Behälter 0,3 m breit und "
                      "0,3 m hoch, Rohr so lang wie der Behälter hoch, Griff fast so hoch wie der Behälter.",
                "en": "Recognisable by: open container, long spout with a rose, handle on the opposite side. Size: container "
                      "0.3 m wide and 0.3 m high, spout as long as the container is high, handle almost as high."}


def extents(p: dict) -> tuple[float, float, float]:
    """Size along the shape's own axes, clamped to something buildable."""
    dia = p.get("diameter", 0.1)
    raw = {"box": (p.get("width"), p.get("depth"), p.get("height")), "sphere": (dia, dia, dia),
           "torus": (dia, dia, p.get("thickness"))}.get(p["shape"], (dia, dia, p.get("length")))
    return tuple(min(20.0, max(0.01, abs(float(v or 0.1)))) for v in raw)


GUIDE = {"de": (
    "Du beschreibst das Objekt als Bauliste in JSON. Ein Programm baut sie und setzt die Teile aneinander, du rechnest "
    "keine Positionen aus. Felder pro Teil:\n"
    "- name: eindeutig. shape: box, sphere, cylinder, cone oder torus. color: Hex.\n"
    "- Maße in Metern: box hat width (x), depth (y), height (z). sphere hat diameter. cylinder und cone haben diameter "
    "und length. torus hat diameter und thickness.\n"
    "- on: Name des Teils, an dem es sitzt, oder ground für den Boden. side: an welche Seite von on es kommt, "
    "front = Vorderseite.\n"
    "Nur wenn nötig:\n- shift [x, y, z]: Abstand von der Mitte dieser Seite in Metern, x negativ = links, z positiv = höher.\n"
    "- points: wohin die Spitze oder Achse zeigt, zum Beispiel front. Ohne points steht das Teil aufrecht.\n"
    "- open_top: true macht aus diesem Teil einen oben offenen Behälter. Kein eigenes Teil für den Hohlraum.\n"
    "- tilt: Grad, um die das Teil an seiner hinteren Unterkante nach hinten aufklappt, für offene Klappen und Deckel zum Beispiel 70.\n"
    "Nenne jedes sichtbare Teil einmal, meist reichen 5 bis 20 Teile. Achte auf stimmige Proportionen. Beispiel für eine Gießkanne:\n"), "en": (
    "Describe the object as a parts list in JSON. A program builds it and sets the parts in contact, you do not calculate "
    "positions. Fields per part:\n"
    "- name: unique. shape: box, sphere, cylinder, cone or torus. color: hex.\n"
    "- Sizes in metres: box has width (x), depth (y), height (z). sphere has diameter. cylinder and cone have diameter and "
    "length. torus has diameter and thickness.\n"
    "- on: name of the part it is attached to, or ground. side: the side of that part it touches, front = the front.\n"
    "Only if needed:\n"
    "- shift [x, y, z]: distance from the middle of that side in metres, x negative = left, z positive = higher.\n"
    "- points: where the tip or axis points, for example front. Without points the part stands upright.\n"
    "- open_top: true makes this part a container that is open at the top. No separate part for the hole.\n"
    "- tilt: degrees by which the part swings open backwards at its lower back edge, for open lids for example 70.\n"
    "Name every visible part once, usually 5 to 20 parts are enough. Keep the proportions right. Example for a watering can:\n")}
PLAN = {"de": "Schreibe zuerst in plan, woran man genau dieses Objekt erkennt, welche Teile es dafür braucht und wie groß sie "
              "im Verhältnis zueinander sind. Dann baue in parts genau das.\n",
        "en": "First write in plan what makes exactly this object recognisable, which parts that takes and how big they are "
              "compared with each other. Then build exactly that in parts.\n"}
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
GROUND = """
from mathutils import Vector
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
low = min((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
for o in objs: o.matrix_world.translation.z -= low
bpy.context.view_layer.update()
"""


# Short, as a user would write them. No grader of their own: blind.py asks a vision model what it sees.
SENTENCES = {"lamp": "Baue eine Stehlampe.", "tree": "Baue einen Laubbaum.", "house": "Baue ein kleines Haus.",
             "car": "Baue ein Auto.", "mug": "Baue eine Kaffeetasse.", "well": "Baue einen alten Steinbrunnen."}


# Templates for small models: a large model builds these once, library.py keeps the ones a vision model recognised.
# A small model then picks the closest one and adapts it. No object of the development or test tasks may be in here.
LIBRARY = {"rocket": "Baue eine Rakete.", "mushroom": "Baue einen Pilz.", "barrel": "Baue ein Holzfass.",
           "bed": "Baue ein Bett.", "truck": "Baue einen Lastwagen.", "train": "Baue eine Dampflok.",
           "plane": "Baue ein Flugzeug.", "dog": "Baue einen Hund.", "tent": "Baue ein Zelt.",
           "cactus": "Baue einen Kaktus.", "windmill": "Baue eine Windmühle.", "castle": "Baue eine Burg.",
           "bucket": "Baue einen Eimer mit Henkel.", "shelf": "Baue ein Bücherregal.", "sword": "Baue ein Schwert.",
           "streetsign": "Baue ein Straßenschild.", "pencil": "Baue einen Bleistift.", "cake": "Baue eine Torte mit Kerzen.",
           "duck": "Baue eine Ente.", "sofa": "Baue ein Sofa.", "guitar": "Baue eine Gitarre.",
           "campfire": "Baue ein Lagerfeuer.", "bridge": "Baue eine kleine Holzbrücke.", "teapot": "Baue eine Teekanne.",
           "bus": "Baue einen Bus.", "tractor": "Baue einen Traktor.", "ship": "Baue ein Frachtschiff.",
           "helicopter": "Baue einen Hubschrauber.", "motorcycle": "Baue ein Motorrad.",
           "cat": "Baue eine sitzende Katze.", "fish": "Baue einen Fisch.", "owl": "Baue eine Eule.",
           "horse": "Baue ein Pferd.", "elephant": "Baue einen Elefanten.", "penguin": "Baue einen Pinguin.",
           "flower": "Baue eine Blume.", "pumpkin": "Baue einen Kürbis.", "icecream": "Baue eine Eistüte.",
           "burger": "Baue einen Hamburger.", "hammer": "Baue einen Hammer.", "axe": "Baue eine Axt.",
           "shield": "Baue einen Ritterschild.", "crown": "Baue eine Krone.", "key": "Baue einen Schlüssel.",
           "clock": "Baue eine Standuhr.", "television": "Baue einen Fernseher.",
           "laptop": "Baue einen aufgeklappten Laptop.", "fridge": "Baue einen Kühlschrank.",
           "stove": "Baue einen Küchenherd.", "bathtub": "Baue eine Badewanne.",
           "mailbox": "Baue einen Briefkasten auf einem Pfosten.", "fence": "Baue einen Holzzaun.",
           "church": "Baue eine Kirche.", "vase": "Baue eine Vase mit Blumen.", "bottle": "Baue eine Flasche.",
           "pan": "Baue eine Bratpfanne.", "drum": "Baue eine Trommel mit zwei Stöcken.",
           "piano": "Baue ein Klavier.", "telescope": "Baue ein Teleskop auf einem Stativ.",
           "cannon": "Baue eine alte Kanone auf Rädern."}
LIBRARY |= motifs.ORDERS
LIBRARY_FILE = HERE / "library.json"


# Orders with a close template in the library: shows what a small model makes of a real hit.
HITS = {"coach": "Baue einen Reisebus.", "swan": "Baue einen Schwan.", "doublebed": "Baue ein Doppelbett.",
        "armchair": "Baue einen gemütlichen Sessel.", "chapel": "Baue eine Kapelle.", "stopsign": "Baue ein Stoppschild.",
        "dagger": "Baue einen Dolch.", "winebottle": "Baue eine Weinflasche.", "weddingcake": "Baue eine Hochzeitstorte.",
        "sunflower": "Baue eine Sonnenblume.", "oven": "Baue einen Backofen.", "spaceship": "Baue ein Raumschiff."}
# Orders for the comparison of template authors: the same five templates by Claude or by Qwen4 (library-*.json).
AUTHORS = {"blue_excavator": "Baue einen blauen Bagger.", "boar": "Baue ein braunes Wildschwein.",
           "black_knight": "Baue einen schwarzen Ritter mit goldenem Schild.", "marble_temple": "Baue einen weißen Marmortempel.",
           "soup_cauldron": "Baue einen Kupferkessel mit roter Suppe."}
HITS |= AUTHORS


def pick_template(client: ChatClient, order: str, library: dict, seed: int) -> str | None:
    """The model names the template whose build comes closest to the order, or none. The grammar allows only existing ones.
    Best of four ways to ask, see pick.py: without "none" it took a cooker for a lamp."""
    names = sorted(library)
    schema = {"type": "object", "additionalProperties": False, "required": ["answer"],
              "properties": {"answer": {"type": "string", "enum": [*names, "none"]}}}
    comp = client.chat([{"role": "user", "content": f"Order: {order}\nWhich of these objects is the same kind of thing, or built "
                         f"most like it? {', '.join(names)}. Answer none if no object on the list is built in a similar way."}],
                       max_tokens=60, temperature=0, seed=seed, reasoning="off",
                       response_format={"type": "json_schema", "json_schema": {"name": "pick", "strict": True, "schema": schema}})
    answer = json.loads(comp.content)["answer"]
    return None if answer == "none" else answer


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


MAX_REMOVE, MAX_ADD = 2, 4
EDIT = {"en": ("The list below is a finished {name}. It stays as it is, you only adapt it to the ordered object:\n"
               "- stretch: factors for width, depth and height of the whole object, from 0.5 to 2. [1, 1, 1] keeps it.\n"
               "- recolor: name of a part and its new color.\n"
               "- remove: at most 2 small parts that the ordered object does not have.\n"
               "- add: at most 4 small parts that are missing, in the same format as the list.\n"
               "Leave lists empty if the object already fits.\n"),
        "de": ("Die Liste unten ist fertig: {name}. Sie bleibt, wie sie ist, du passt sie nur an das bestellte Objekt an:\n"
               "- stretch: Faktoren für Breite, Tiefe und Höhe des ganzen Objekts, von 0.5 bis 2. [1, 1, 1] lässt es gleich.\n"
               "- recolor: Name eines Teils und seine neue Farbe.\n"
               "- remove: höchstens 2 kleine Teile, die das bestellte Objekt nicht hat.\n"
               "- add: höchstens 4 kleine Teile, die fehlen, im selben Format wie die Liste.\n"
               "Lass Listen leer, wenn das Objekt schon passt.\n")}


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
        for k in SIZE_FIELDS[p["shape"]]:
            p[k] = float(p[k]) * factor[k]
        if p.get("shift"):
            p["shift"] = [float(v) * f for v, f in zip(p["shift"], (fx, fy, fz))]
    names = {p["name"] for p in parts}
    limit = max(max(extents(p)) for p in parts) / 2  # an added part never outgrows the object
    for p in edit["add"][:MAX_ADD]:
        if p["name"] in names or p["on"] not in names:
            continue
        shrink = min(1.0, limit / max(0.01, *(abs(float(p[k])) for k in SIZE_FIELDS[p["shape"]])))
        parts.append({**p, **{k: float(p[k]) * shrink for k in SIZE_FIELDS[p["shape"]]}})
        names.add(p["name"])
    return parts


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


def build(b: Blender, parts: list[dict]) -> list[str]:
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
            tool("add_shape", kind=SHAPES[p["shape"]], name="__cut", size=[w - 2 * wall, d - 2 * wall, h],
                 location=[c[0], c[1], c[2] + wall])
            tool("boolean", target=p["name"], cutter="__cut")
    for p, *_ in built:
        if abs(p["tilt"]) >= 1:
            b.call({"op": "exec", "code": HINGE.format(names=family(p["name"], order), on=p["on"], side=p["side"], deg=min(120.0, abs(float(p["tilt"]))))})
    if built:
        b.call({"op": "exec", "code": GROUND})
    return problems


def attempt(client: ChatClient, task: str, work, seed: int, think: bool = False, plan: bool = False,
            lang: str = "de", examples: int = 1, library: dict | None = None,
            edit: bool = False) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    example = {"plan": PLAN_EXAMPLE[lang], **EXAMPLE} if plan else EXAMPLE
    order, picked = TASKS.get(task) or SENTENCES.get(task) or HITS.get(task) or LIBRARY[task], None
    if library:
        picked = pick_template(client, order, library, seed)
        if picked is None:  # nothing fits: the general examples instead
            examples = 3
    label = "Example" if lang == "en" else "Beispiel"
    more = "".join(f"\n{label} {en if lang == 'en' else de}:\n{json.dumps(ex, ensure_ascii=False)}"
                   for de, en, ex in MORE_EXAMPLES[:examples - 1])
    if picked:
        more += (f"\n{label} {picked}:\n{json.dumps({'parts': library[picked]}, ensure_ascii=False)}\n"
                 + ("Use this as a starting point: keep what fits, change shapes, sizes and colours, add what is missing and "
                    "leave out what does not belong to: " if lang == "en" else
                    "Nimm das als Ausgangspunkt: Behalte, was passt, ändere Formen, Maße und Farben, ergänze, was fehlt, und "
                    "lass weg, was nicht dazugehört, für: ") + order)
    msgs = [{"role": "user", "content": f"{order}\n\n{COMMON_EN if lang == 'en' else COMMON}\n\n"
             f"{PLAN[lang] if plan else ''}{GUIDE[lang]}{json.dumps(example, ensure_ascii=False)}{more}"}]
    schema = PLAN_SCHEMA if plan else SCHEMA
    edit = edit and picked is not None
    if edit:
        schema = edit_schema(library[picked])
        msgs[0]["content"] = (f"{order}\n\n{COMMON_EN if lang == 'en' else COMMON}\n\n{GUIDE[lang].rsplit(chr(10), 2)[0]}\n\n"
                              f"{EDIT[lang].format(name=picked)}{json.dumps({'parts': library[picked]}, ensure_ascii=False)}\n\n{order}")
    trace, tokens, problems, asks, model_s = [], 0, [], 0, 0.0
    with Blender() as b:
        for asks in (1, 2):
            comp = client.chat(msgs, max_tokens=12000 if think else 4096, temperature=0.6, seed=seed + asks,
                               reasoning="on" if think else "off",
                               response_format={"type": "json_schema", "json_schema": {"name": "parts", "strict": True, "schema": schema}},
                               deadline=time.perf_counter() + 600)
            if trace and comp.content == trace[-1]["answer"]:
                break  # the same list again: nothing to gain
            tokens += comp.output_tokens or 0
            model_s += comp.total_s or 0
            try:
                answer = json.loads(comp.content)
                parts = apply_edit(library[picked], answer) if edit else answer["parts"]
                problems = build(b, parts)
            except (json.JSONDecodeError, KeyError) as exc:
                problems = [f"Die Bauliste war nicht vollständig ({type(exc).__name__}). Fasse dich kürzer."]
            trace.append({"answer": comp.content, "problems": problems})
            if not problems:
                break
            msgs += [{"role": "assistant", "content": comp.content}, {"role": "user", "content":
                     "Beim Bauen gab es Probleme:\n- " + "\n- ".join(problems) + "\nGib die ganze Bauliste korrigiert aus."}]
        scene = b.call({"op": "scene"})
        for view in ("iso", "front"):
            b.call({"op": "render", "path": str(work / f"final-{view}.png"), "size": 512, "view": view}, timeout=120)
    (work / "trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=1), encoding="utf-8")
    (work / "scene.json").write_text(json.dumps(scene, ensure_ascii=False, indent=1), encoding="utf-8")
    score, notes = GRADERS[task](scene["objects"]) if task in GRADERS else (None, ["nur Bildprüfung"])
    return {"score": score, "notes": notes, "objects": len(scene["objects"]), "asks": asks, "tokens": tokens,
            "model_seconds": round(model_s, 1), "template": picked, "open_problems": problems}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3-4b", "phi-4-mini"])
    ap.add_argument("--tasks", nargs="+", default=["snowman", "chest", *SENTENCES])
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--server", help="use a running OpenAI-compatible server, e.g. LM Studio: http://127.0.0.1:1234")
    ap.add_argument("--plan", action="store_true", help="the model first says what makes the object recognisable")
    ap.add_argument("--lang", default="de", choices=["de", "en"], help="language of the guide")
    ap.add_argument("--examples", type=int, default=1, choices=[1, 2, 3], help="examples in the guide")
    ap.add_argument("--library", nargs="?", const=str(LIBRARY_FILE), help="start from the closest template (default: library.json)")
    ap.add_argument("--parallel", type=int, default=1,
                    help="orders at the same time: faster overall, but seconds per object no longer comparable")
    ap.add_argument("--edit", action="store_true", help="with --library: the template stays, the model names a few small changes")
    ap.add_argument("--think", action="store_true", help="let the model reason before it answers")
    a = ap.parse_args()
    library = json.loads(Path(a.library).read_text(encoding="utf-8")) if a.library else None
    author = Path(a.library).stem.removeprefix("library") if a.library else ""
    variant = "".join([a.lang if a.lang != "de" else "", "-plan" if a.plan else "", f"-ex{a.examples}" if a.examples > 1 else "", f"-lib{len(library)}n{author}{'-edit2' if a.edit else ''}" if library else "", "-think" if a.think else ""]).strip("-")
    out = HERE / "blueprint-results.jsonl"
    old = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    done = {(r["model"], r["task"], r["seed"], r["version"], r.get("variant", "")) for r in old if not r.get("error")}
    cfg = load_config()
    cfg["server"]["cache_ram_mb"] = 0

    lock = Lock()

    def run_tasks(client: ChatClient, name: str, ctx: int | None, memory: dict | None) -> None:
        def one(job: tuple[str, int]) -> None:
            task, seed = job
            folder = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
            work = HERE / "work" / f"{folder}-{task}-blueprint{VERSION}{'-' + variant if variant else ''}-{seed}"
            t0 = time.perf_counter()
            try:
                res = attempt(client, task, work, seed, a.think, a.plan, a.lang, a.examples, library, a.edit)
            except Exception as exc:  # noqa: BLE001 - record, go on
                res = {"score": 0.0, "notes": [f"Fehler: {type(exc).__name__}: {str(exc)[:200]}"], "error": True}
            rec = {"model": name, "task": task, "bench": "blueprint", "version": VERSION, "seed": seed, "ctx": ctx,
                   "think": a.think, "variant": variant, "memory": memory, "parallel": a.parallel,
                   "seconds": round(time.perf_counter() - t0, 1), **res, "work": str(work.relative_to(HERE))}
            with lock, open(out, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                score = "–" if rec["score"] is None else rec["score"]
                print(f"{name:14s} {task:8s} seed {seed}: {score:>5} asks {res.get('asks')} tokens {res.get('tokens')} "
                      f"{rec['seconds']} s · {'; '.join(res['notes'])[:150]}", flush=True)

        jobs = [(t, seed) for seed in range(42, 42 + a.reps) for t in a.tasks if (name, t, seed, VERSION, variant) not in done]
        with ThreadPoolExecutor(a.parallel) as pool:
            list(pool.map(one, jobs))

    if a.server:  # the person's own server holds the model: we neither load nor stop anything
        for name in a.models:
            client = ChatClient(a.server, None, model=name, timeout_s=900)
            run_tasks(client, name, None, None)
            client.close()
        return
    for name in a.models:
        # Same flags as `bench run`. Models with an n-gram table (Qwen4) keep it on the SSD: mmap plus lazy mode.
        model = gguf.inspect(MODELS[name]["path"]).to_dict()
        ctx = 2 * CTX if a.think else CTX  # per order
        need, avail = ram_need_mb(model, False, cfg, ctx * a.parallel) + BLENDER_MB * a.parallel, system.mem_available_mb() or 0
        if need > avail:
            print(f"{name}: übersprungen, zu wenig freier Speicher ({avail / 1024:.1f} GB frei, "
                  f"etwa {need / 1024:.1f} GB nötig)", flush=True)
            continue
        args = server_args(model, cfg, None, ctx * a.parallel, False)
        args[args.index("-np") + 1] = str(a.parallel)
        with LlamaServer(str(LLAMA), args, HERE / f"server-blueprint-{name}.log") as server:
            client = ChatClient(server.base_url, server.api_key, timeout_s=900)
            memory = server.memory_report()  # model, KV cache and compute buffers as llama-server allocated them
            print(f"{name}: Speicher {memory}", flush=True)
            run_tasks(client, name, ctx, memory)
            client.close()
        time.sleep(20)


if __name__ == "__main__":
    main()
