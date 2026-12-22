"""Builds a Thing in the Blender sandbox, renders it and saves it as GLB with its motions.

  .venv/bin/python experiments/blender/plans/build.py cat OUT_DIR [--count 12] [--seed 1] [--glb]
"""

import argparse
import base64
import importlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from host import Blender  # noqa: E402

import plans  # noqa: E402

CODE = r'''
import json
D = json.loads(DATA)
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
        bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=.5, depth=1, end_fill_type="NOTHING", rotation=(math.pi / 2, 0, 0))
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
print("TRIS", tris)
if D["glb"]:
    for e in J.values():
        for tr in (e.animation_data.nla_tracks if e.animation_data else []): tr.mute = False
    bpy.ops.export_scene.gltf(filepath=D["glb"], export_format="GLB", export_animation_mode="NLA_TRACKS", export_yup=True)
    for e in J.values():
        for tr in (e.animation_data.nla_tracks if e.animation_data else []): tr.mute = True
'''
POSE = r'''
import json
for role, rot in json.loads(DATA).items():
    bpy.data.objects[role].rotation_euler = [math.radians(v) for v in rot]
'''


def run(b: Blender, code: str, data) -> str:
    r = b.call({"op": "exec", "code": f"import base64\nDATA = base64.b64decode('{base64.b64encode(json.dumps(data).encode()).decode()}').decode()\n{code}"}, timeout=120)
    if "error" in r:
        raise RuntimeError(f"{r['error']} {r.get('trace')}")
    return r["stdout"]


def build(b: Blender, thing: plans.Thing, level: int = 3, glb: Path | None = None) -> int:
    """Returns the number of triangles."""
    b.call({"op": "reset"})
    out = run(b, CODE, {"joints": thing.joints, "parts": thing.parts, "motions": thing.motions, "level": level, "glb": str(glb) if glb else None})
    return int(out.split("TRIS")[1].split()[0])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"), ap.add_argument("out", type=Path)
    ap.add_argument("--count", type=int, default=12), ap.add_argument("--seed", type=int, default=1), ap.add_argument("--level", type=int, default=3)
    ap.add_argument("--glb", action="store_true")
    a = ap.parse_args()
    plan, rng = importlib.import_module(f"plans.{a.plan}"), random.Random(a.seed)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with Blender() as b:
        for i in range(a.count):
            f = {k: v[0] if i == 0 else rng.choice(v) for k, v in plan.FIELDS.items()}
            thing = plan.make(f, random.Random(a.seed * 1000 + i))
            tris = build(b, thing, a.level, out / f"{a.plan}-{i:02d}.glb" if a.glb else None)
            b.call({"op": "render", "path": str(out / f"{a.plan}-{i:02d}.png"), "size": 400, "view": "iso"}, timeout=120)
            (out / f"{a.plan}-{i:02d}.json").write_text(json.dumps(f, ensure_ascii=False))
            print(f"{i:02d} {tris:6d} Dreiecke {len(thing.parts):3d} Teile  {', '.join(f.values())}", flush=True)


if __name__ == "__main__":
    main()
