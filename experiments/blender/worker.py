"""Runs inside headless Blender. Reads one JSON command per line on stdin, answers with one line
'@@JSON {...}' on stdout (Blender prints its own lines too, so the prefix marks ours).

Commands:
  {"op": "exec", "code": "..."}                 run model bpy code (raw workbench)
  {"op": "tool", "name": "...", "args": {...}}   narrow workbench
  {"op": "scene"}                                scene graph for the grader and for text feedback
  {"op": "render", "path": "...", "size": 512, "view": "front"|"iso"|"top"|"side"}
  {"op": "reset"}
"""

import contextlib
import io
import json
import math
import sys
import traceback

import bpy
from mathutils import Vector

KINDS = {"cube", "sphere", "cylinder", "cone", "torus", "plane"}


def reply(obj):
    sys.stdout.write("@@JSON " + json.dumps(obj) + "\n")
    sys.stdout.flush()


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"


def world_bbox(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return [round(v, 4) for v in lo], [round(v, 4) for v in hi]


def obj_color(obj):
    mat = obj.active_material
    if not mat:
        return None
    if mat.use_nodes and mat.node_tree:
        node = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if node:
            c = node.inputs["Base Color"].default_value
            return [round(c[0], 3), round(c[1], 3), round(c[2], 3)]
    c = mat.diffuse_color
    return [round(c[0], 3), round(c[1], 3), round(c[2], 3)]


def scene_graph():
    out = []
    for obj in bpy.context.scene.objects:
        if obj.type not in ("MESH", "CURVE", "META", "SURFACE", "FONT"):
            continue
        lo, hi = world_bbox(obj)
        out.append({
            "name": obj.name, "type": obj.type,
            "kind": obj.get("atelier_kind") or obj.data.name.split(".")[0].lower(),
            "bbox_min": lo, "bbox_max": hi,
            "center": [round((a + b) / 2, 4) for a, b in zip(lo, hi)],
            "size": [round(b - a, 4) for a, b in zip(lo, hi)],
            "color": obj_color(obj),
            "parent": obj.parent.name if obj.parent else None,
            "verts": len(obj.data.vertices) if obj.type == "MESH" else None,
        })
    return out


def material(obj, rgb):
    mat = bpy.data.materials.new(name=f"{obj.name}_mat")
    mat.use_nodes = True
    node = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    node.inputs["Base Color"].default_value = (*rgb, 1.0)
    mat.diffuse_color = (*rgb, 1.0)
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def parse_color(value):
    if isinstance(value, str):
        h = value.lstrip("#")
        if len(h) != 6:
            raise ValueError("Farbe als Hex wie '#ff8800'")
        return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return [float(v) for v in value[:3]]
    raise ValueError("Farbe als Hex wie '#ff8800' oder [r, g, b] von 0 bis 1")


def get(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise ValueError(f"Objekt '{name}' gibt es nicht. Vorhanden: {[o.name for o in bpy.data.objects]}")
    return obj


def vec(v, n=3, name="Wert"):
    if not isinstance(v, (list, tuple)) or len(v) != n:
        raise ValueError(f"{name}: Liste mit {n} Zahlen erwartet")
    return [float(x) for x in v]


SIDES = {"top": (2, 1), "bottom": (2, -1), "back": (1, 1), "front": (1, -1), "right": (0, 1), "left": (0, -1)}


def place(obj, target, side, offset):
    """Move obj until it touches the real surface of target (ray cast, so round shapes work too)."""
    bpy.context.view_layer.update()
    off = vec(offset if offset is not None else [0, 0, 0], name="offset")
    lo, hi = (Vector(v) for v in world_bbox(obj))
    mid = (lo + hi) / 2
    if target == "ground":
        obj.matrix_world.translation += Vector((off[0] - mid.x, off[1] - mid.y, -lo.z))
        bpy.context.view_layer.update()
        return {"ok": True, "center": [round(v, 3) for v in sum((Vector(v) for v in world_bbox(obj)), Vector()) / 2]}
    if side not in SIDES:
        raise ValueError(f"side muss einer von {list(SIDES)} sein")
    tgt = get(target)
    if tgt is obj or tgt.type != "MESH":
        raise ValueError("target muss ein anderes Objekt mit Oberfläche sein")
    axis, sign = SIDES[side]
    tlo, thi = (Vector(v) for v in world_bbox(tgt))
    start = (tlo + thi) / 2 + Vector([0 if i == axis else off[i] for i in range(3)])
    start[axis] = (thi[axis] + 1) if sign > 0 else (tlo[axis] - 1)
    ray = Vector([-sign if i == axis else 0 for i in range(3)])
    inv = tgt.matrix_world.inverted()
    hit, point, _, _ = tgt.ray_cast(inv @ start, (inv.to_3x3() @ ray).normalized())
    if not hit:
        half = [round((thi[i] - tlo[i]) / 2, 3) for i in range(3)]
        raise ValueError(f"offset liegt neben {tgt.name}: von der Mitte sind höchstens ±{half} möglich, "
                         "bei runden Formen weniger")
    surface = (tgt.matrix_world @ point)[axis]
    extent = hi[axis] - lo[axis]
    sink = min(0.05 * extent, 0.02)  # overlap a little, so the parts really touch
    want = start.copy()
    want[axis] = surface + sign * (extent / 2 - sink)
    obj.matrix_world.translation += want - mid
    bpy.context.view_layer.update()
    return {"ok": True, "center": [round(v, 3) for v in want]}


def tool(name, a):
    if name == "add_shape":
        kind = a.get("kind")
        if kind not in KINDS:
            raise ValueError(f"kind muss einer von {sorted(KINDS)} sein")
        loc = vec(a.get("location", [0, 0, 0]), name="location")
        size = vec(a.get("size", [1, 1, 1]), name="size")  # full extent in x, y, z (metres)
        rot = vec(a.get("rotation", [0, 0, 0]), name="rotation")  # degrees
        ops = {"cube": bpy.ops.mesh.primitive_cube_add, "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
               "cylinder": bpy.ops.mesh.primitive_cylinder_add, "cone": bpy.ops.mesh.primitive_cone_add,
               "torus": bpy.ops.mesh.primitive_torus_add, "plane": bpy.ops.mesh.primitive_plane_add}
        ops[kind](location=loc)
        obj = bpy.context.active_object
        # Primitives are 2 m wide (torus: ~2.5 m): scale them to the requested full extent.
        dims = obj.dimensions
        obj.scale = [size[i] / dims[i] if dims[i] > 1e-6 else 1 for i in range(3)]
        obj.rotation_euler = [math.radians(r) for r in rot]
        obj["atelier_kind"] = kind
        if a.get("name"):
            obj.name = str(a["name"])[:60]
        if a.get("color") is not None:
            material(obj, parse_color(a["color"]))
        bpy.context.view_layer.update()
        return {"ok": True, "name": obj.name}
    if name == "transform":
        obj = get(a.get("name"))
        if "location" in a:
            obj.location = vec(a["location"], name="location")
        if "rotation" in a:
            obj.rotation_euler = [math.radians(r) for r in vec(a["rotation"], name="rotation")]
        if "size" in a:
            size = vec(a["size"], name="size")
            obj.scale = (1, 1, 1)
            bpy.context.view_layer.update()
            dims = obj.dimensions
            obj.scale = [size[i] / dims[i] if dims[i] > 1e-6 else 1 for i in range(3)]
        bpy.context.view_layer.update()
        return {"ok": True}
    if name == "place":
        return place(get(a.get("name")), a.get("target"), a.get("side", "top"), a.get("offset"))
    if name == "move_by":
        obj, by = get(a.get("name")), vec(a.get("by"), name="by")
        obj.matrix_world.translation += Vector(by)
        bpy.context.view_layer.update()
        lo, hi = world_bbox(obj)
        return {"ok": True, "center": [round((p + q) / 2, 3) for p, q in zip(lo, hi)]}
    if name == "set_color":
        material(get(a.get("name")), parse_color(a.get("color")))
        return {"ok": True}
    if name == "boolean":
        target, cutter = get(a.get("target")), get(a.get("cutter"))
        op = {"difference": "DIFFERENCE", "union": "UNION", "intersect": "INTERSECT"}.get(a.get("operation", "difference"))
        if not op:
            raise ValueError("operation: difference, union oder intersect")
        mod = target.modifiers.new("bool", "BOOLEAN")
        mod.operation, mod.object = op, cutter
        bpy.context.view_layer.objects.active = target
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter, do_unlink=True)
        return {"ok": True}
    if name == "parent":
        child, par = get(a.get("child")), get(a.get("parent"))
        mw = child.matrix_world.copy()
        child.parent = par
        child.matrix_world = mw
        return {"ok": True}
    if name == "delete":
        bpy.data.objects.remove(get(a.get("name")), do_unlink=True)
        return {"ok": True}
    raise ValueError(f"unbekanntes Werkzeug {name}")


def render(path, size=512, view="iso"):
    scene = bpy.context.scene
    objs = [o for o in scene.objects if o.type == "MESH"]
    if objs:
        los, his = zip(*(world_bbox(o) for o in objs))
        lo = [min(v[i] for v in los) for i in range(3)]
        hi = [max(v[i] for v in his) for i in range(3)]
    else:
        lo, hi = [-1, -1, 0], [1, 1, 2]
    # Workbench shows the viewport colour. Model code (raw) often sets only the shader node: copy it over.
    for mat in {m for o in objs for m in o.data.materials if m and m.use_nodes and m.node_tree}:
        node = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if node:
            mat.diffuse_color = node.inputs["Base Color"].default_value
    center = Vector([(a + b) / 2 for a, b in zip(lo, hi)])
    radius = max(0.02, (Vector(hi) - Vector(lo)).length / 2)
    dirs = {"front": Vector((0, -1, 0.15)), "side": Vector((1, 0, 0.15)), "top": Vector((0, -0.01, 1)),
            "iso": Vector((1, -1.2, 0.8))}
    d = dirs.get(view, dirs["iso"]).normalized()
    cam_data = bpy.data.cameras.new("look_cam")
    cam = bpy.data.objects.new("look_cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = center + d * radius * 3.2
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.lens = 50
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.color_type = "MATERIAL"
    shading.show_shadows = True
    shading.show_cavity = True
    scene.render.resolution_x = scene.render.resolution_y = int(size)
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
    finally:
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.cameras.remove(cam_data)
    return {"ok": True, "path": path}


def main():
    reset()
    reply({"ready": True, "version": bpy.app.version_string})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            cmd = json.loads(line)
            op = cmd.get("op")
            if op == "exec":
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    exec(compile(cmd["code"], "<modell>", "exec"), {"bpy": bpy, "math": math, "Vector": Vector})
                bpy.context.view_layer.update()
                reply({"ok": True, "stdout": buf.getvalue()[-2000:]})
            elif op == "tool":
                reply(tool(cmd["name"], cmd.get("args") or {}))
            elif op == "scene":
                reply({"ok": True, "objects": scene_graph()})
            elif op == "render":
                reply(render(cmd["path"], cmd.get("size", 512), cmd.get("view", "iso")))
            elif op == "reset":
                reset()
                reply({"ok": True})
            else:
                reply({"error": f"unbekannte op {op}"})
        except Exception as exc:  # noqa: BLE001 - every model error goes back as text
            tb = traceback.format_exc().splitlines()
            reply({"error": f"{type(exc).__name__}: {exc}", "trace": tb[-4:]})


main()
