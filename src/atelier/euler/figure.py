"""Animals from one set of rules: the model describes proportions (fourlegs.py), code builds body, joints and motions.

Fields can be changed by sentence (only the changed ones come from the model) or directly with sliders.
"""

from __future__ import annotations

import json
import random

from atelier.euler import fourlegs
from atelier.euler.thing import Thing

EXTRA = {"young": {"type": "boolean"}, "cuteness": {"type": "integer", "minimum": 0, "maximum": 2}}
PROPERTIES = {**fourlegs.SCHEMA["properties"], **EXTRA}
SCHEMA = {**fourlegs.SCHEMA, "required": list(PROPERTIES), "properties": PROPERTIES}
CHANGE_SCHEMA = {**SCHEMA, "required": [], "minProperties": 1}
KIND = {"type": "object", "additionalProperties": False, "required": ["answer"], "properties": {"answer": {"type": "string", "enum": ["yes", "no"]}}}
GUIDE = (f"All lengths are shares of the shoulder height.\n{fourlegs.GUIDE}\n- young: true only if a baby animal is ordered\n"
         "- cuteness: 0 normal, 1 cute, 2 very cute, only if ordered")


def kind_prompt(order: str) -> str:
    return (f"Order: {order}\nIs the ordered object itself an animal that stands on four legs, and nothing else? A house, toy, vehicle, hat or "
            "statue for or with an animal is no. Birds, fish, snakes, insects and people are no. Answer yes or no.")


def make_prompt(order: str) -> str:
    known = "\n".join(f"{n}: {json.dumps(f)}" for n, f in fourlegs.KNOWN.items())
    return f"Describe the ordered animal by its proportions. {GUIDE}\n\nExamples:\n{known}\n\nOrder: {order}"


def change_prompt(fields: dict, wish: str) -> str:
    return (f"The fields describe a finished 3D animal. {GUIDE}\n\nAnimal now: {json.dumps(fields)}\n\nThe user says: {wish}\n"
            "Answer only with the fields that become different, with their new values.")


def tidy(fields: dict) -> dict:
    """Only known fields, inside their limits, whatever model or app sent."""
    out = {}
    for k, s in PROPERTIES.items():
        if k not in fields:
            continue
        v = fields[k]
        if s["type"] in ("number", "integer"):
            v = min(s["maximum"], max(s["minimum"], float(v)))
            out[k] = int(v) if s["type"] == "integer" else round(v, 3)
        elif s["type"] == "boolean":
            out[k] = bool(v)
        elif "enum" in s and v in s["enum"]:
            out[k] = v
        elif k in fourlegs.COLORS and isinstance(v, str) and len(v) == 7 and v[0] == "#" and all(c in "0123456789abcdef" for c in v[1:]):
            out[k] = v
    return out


def make(fields: dict) -> Thing:
    return fourlegs.make(fields, random.Random(42), fields.get("cuteness", 0), fields.get("young", False))


def controls(fields: dict) -> list[dict]:
    """What the app shows: one slider, list, switch or colour per field."""
    out = []
    for k, s in PROPERTIES.items():
        c = {"name": k, "value": fields.get(k)}
        if s["type"] in ("number", "integer"):
            c |= {"type": "range", "min": s["minimum"], "max": s["maximum"], "step": 1 if s["type"] == "integer" else 0.01}
        elif "enum" in s:
            c |= {"type": "choice", "options": s["enum"]}
        else:
            c["type"] = "flag" if s["type"] == "boolean" else "color"
        out.append(c)
    return out


CODE = r'''
import base64, json
D = json.loads(base64.b64decode("__DATA__").decode())
SEG = {1: 8, 2: 12, 3: 18, 4: 26}[D["level"]]
def mesh(p):
    s, n = p["shape"], SEG
    if s == "ball": bpy.ops.mesh.primitive_uv_sphere_add(segments=n, ring_count=max(5, n // 2), radius=.5)
    elif s == "box": bpy.ops.mesh.primitive_cube_add(size=1)
    elif s == "cone": bpy.ops.mesh.primitive_cone_add(vertices=n, radius1=.5, radius2=.04, depth=1)
    elif s == "taper": bpy.ops.mesh.primitive_cone_add(vertices=n, radius1=.5, radius2=.5 * p.get("ratio", 1), depth=1)
    elif s == "rod": bpy.ops.mesh.primitive_cylinder_add(vertices=max(4, n // 4), radius=.5, depth=1)
    elif s == "wedge": bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=.5, depth=1)
    elif s == "ring":
        bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=.5, depth=1, end_fill_type="NGON", rotation=(math.pi / 2, 0, 0))
        bpy.ops.object.transform_apply(rotation=True)
    o = bpy.context.active_object
    o.scale = p["size"]; o.rotation_euler = [math.radians(v) for v in p["rot"]]; o.location = p["at"]
    if s not in ("box", "wedge"): bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40)) if D["level"] > 1 else None
    return o
mats = {}
def mat(c):
    if c not in mats:
        m = mats[c] = bpy.data.materials.new(c); m.use_nodes = True
        rgb = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]; m.diffuse_color = (*rgb, 1)
        b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (*[v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb], 1)
        b.inputs["Roughness"].default_value = .8
    return mats[c]
J = {}
for name, j in D["joints"].items():
    e = J[name] = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(e)
    par = D["joints"].get(j["parent"], {"at": [0, 0, 0]})["at"]
    if j["parent"]: e.parent = J[j["parent"]]
    e.location = [a - b for a, b in zip(j["at"], par)]; e.empty_display_size = .01
groups = {}
for p in D["parts"]:
    if p["level"] <= D["level"]:
        o = mesh(p); o.data.materials.append(mat(p["color"])); groups.setdefault(p["joint"], []).append(o)
for name, objs in groups.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1: bpy.ops.object.join()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    o = bpy.context.active_object; o.name = o.data.name = "mesh_" + name
    at = D["joints"][name]["at"]
    for v in o.data.vertices: v.co -= Vector(at)
    o.parent = J[name]
scene = bpy.context.scene; scene.render.fps = 30
for motion, tracks in D["motions"].items():
    for role, keys in tracks.items():
        e = J[role]; e.rotation_mode = "XYZ"; e.animation_data_create()
        a = bpy.data.actions.new(motion + "_" + role); e.animation_data.action = a
        for sec, rot in keys:
            e.rotation_euler = [math.radians(v) for v in rot]; e.keyframe_insert("rotation_euler", frame=1 + sec * 30)
        tr = e.animation_data.nla_tracks.new(); tr.name = motion
        tr.strips.new(motion, 1, a).name = motion; tr.mute = True
        e.animation_data.action = None; e.rotation_euler = (0, 0, 0)
bpy.context.view_layer.update()
tris = sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)
out = []
for name in D["joints"]:
    o = bpy.data.objects.get("mesh_" + name)
    if o is None: continue
    m = o.data; m.calc_loop_triangles(); at = D["joints"][name]["at"]
    pieces = {}
    for t in m.loop_triangles:
        color = m.materials[t.material_index].name[:7]
        seen, vert, tri = pieces.setdefault(color, ({}, [], []))
        for loop, v in zip(t.loops, t.vertices):
            n = tuple(round(x, 2) for x in m.corner_normals[loop].vector)
            if (v, n) not in seen:
                seen[v, n] = len(seen)
                vert += [round(a + b, 4) for a, b in zip(m.vertices[v].co, at)] + list(n)
            tri.append(seen[v, n])
    edges = {}
    for f in m.polygons:
        for e in f.edge_keys: edges[e] = edges.get(e, 0) + 1
    closed = all(n == 2 for n in edges.values())
    out += [{"name": name, "joint": name, "color": c, "vert": v, "tri": t, "closed": closed} for c, (_, v, t) in pieces.items()]
for e in J.values():
    for tr in (e.animation_data.nla_tracks if e.animation_data else []): tr.mute = False
bpy.ops.export_scene.gltf(filepath=D["glb"], export_format="GLB", export_animation_mode="NLA_TRACKS", export_yup=True)
open(D["mesh"], "w", encoding="utf-8").write(json.dumps(out))
'''
