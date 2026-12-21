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
VERSION = 2
CTX = 8192  # one short answer: far less memory than the tool loop
SHAPES = {"box": "cube", "sphere": "sphere", "cylinder": "cylinder", "cone": "cone", "torus": "torus"}
SIDES = ["top", "bottom", "front", "back", "left", "right"]
_num = {"type": "number"}
PART = {
    "name": {"type": "string", "maxLength": 30}, "shape": {"type": "string", "enum": list(SHAPES)},
    "width": _num, "depth": _num, "height": _num, "color": {"type": "string", "pattern": "^#[0-9a-f]{6}$"},
    "on": {"type": "string", "maxLength": 30}, "side": {"type": "string", "enum": SIDES},
    "shift": {"type": "array", "items": _num, "minItems": 3, "maxItems": 3},
    "points": {"type": "string", "enum": ["up", "front", "back", "left", "right"]},
    "hollow": {"type": "boolean"}, "tilt": _num,
}
REQUIRED = ["name", "shape", "width", "depth", "height", "color", "on", "side"]
DEFAULTS = {"shift": [0, 0, 0], "points": "up", "hollow": False, "tilt": 0}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["parts"], "properties": {"parts": {
    "type": "array", "minItems": 1, "maxItems": 40,
    "items": {"type": "object", "additionalProperties": False, "required": REQUIRED, "properties": PART}}}}
# The example is neither a development nor a test task.
EXAMPLE = {"parts": [
    {"name": "stiel", "shape": "cylinder", "width": 0.3, "depth": 0.3, "height": 0.6, "color": "#f2e6d0", "on": "ground",
     "side": "top"},
    {"name": "hut", "shape": "sphere", "width": 0.9, "depth": 0.9, "height": 0.5, "color": "#c0392b", "on": "stiel",
     "side": "top"},
    {"name": "punkt", "shape": "sphere", "width": 0.12, "depth": 0.12, "height": 0.12, "color": "#ffffff", "on": "hut",
     "side": "front", "shift": [-0.15, 0, 0.05]},
    {"name": "ast", "shape": "cylinder", "width": 0.05, "depth": 0.05, "height": 0.3, "color": "#7a5230", "on": "stiel",
     "side": "right", "points": "right"}]}
GUIDE = (
    "Du beschreibst das Objekt als Bauliste in JSON. Ein Programm baut sie und setzt die Teile aneinander, du rechnest "
    "keine Positionen aus. Felder pro Teil:\n"
    "- name: eindeutig. shape: box, sphere, cylinder, cone oder torus. color: Hex.\n"
    "- width (x), depth (y), height (z): Maße in Metern. Zeigt das Teil mit points zur Seite, ist height seine Länge.\n"
    "- on: Name des Teils, an dem es sitzt, oder ground für den Boden. side: an welche Seite von on es kommt, "
    "front = Vorderseite.\n"
    "Nur wenn nötig:\n- shift [x, y, z]: Abstand von der Mitte dieser Seite in Metern, x negativ = links, z positiv = höher.\n"
    "- points: wohin die Spitze oder Achse zeigt, zum Beispiel front.\n"
    "- hollow: true höhlt das Teil von oben aus.\n"
    "- tilt: Grad, um die das Teil an seiner hinteren Unterkante nach hinten aufklappt.\n"
    "Nenne jedes sichtbare Teil einzeln. Beispiel für einen Pilz:\n")

HINGE = """
import math
from mathutils import Matrix, Vector
o = bpy.data.objects[{name!r}]
pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
p = Vector((0, max(v.y for v in pts), min(v.z for v in pts)))
o.matrix_world = Matrix.Translation(p) @ Matrix.Rotation(math.radians(-{deg}), 4, 'X') @ Matrix.Translation(-p) @ o.matrix_world
bpy.context.view_layer.update()
"""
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
    order, done = [], {"ground"}
    while ready := [p for p in todo if p["on"] in done]:
        order += ready
        done |= {p["name"] for p in ready}
        todo = [p for p in todo if p["name"] not in done]
    loop = [p["name"] for p in todo if p["on"] in names]
    if loop:
        problems.append(f"Kein Weg zum Boden: {', '.join(loop)}. Mindestens ein Teil braucht on = ground.")
    return order, problems


def build(b: Blender, parts: list[dict]) -> list[str]:
    """Build the parts in a fresh scene. Returns what went wrong, in words the model can act on."""
    b.call({"op": "reset"})
    order, problems = check([{**DEFAULTS, **p} for p in parts])

    def tool(op: str, /, **a) -> dict:
        return b.call({"op": "tool", "name": op, "args": a})

    built = []
    for p in order:
        w, d, h = (min(20.0, max(0.01, abs(float(p[k])))) for k in ("width", "depth", "height"))
        rot = {"front": [90, 0, 0], "back": [-90, 0, 0], "left": [0, -90, 0], "right": [0, 90, 0]}.get(p["points"], [0, 0, 0])
        r = tool("add_shape", kind=SHAPES[p["shape"]], name=p["name"], size=[w, d, h], rotation=rot, color=p["color"])
        if "error" in r:
            problems.append(f"'{p['name']}': {r['error']}")
            continue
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
        if p["hollow"] and p["points"] == "up":
            c = next(o for o in b.call({"op": "scene"})["objects"] if o["name"] == p["name"])["center"]
            wall = 0.12 * min(w, d)
            tool("add_shape", kind=SHAPES[p["shape"]], name="__cut", size=[w - 2 * wall, d - 2 * wall, h],
                 location=[c[0], c[1], c[2] + wall])
            tool("boolean", target=p["name"], cutter="__cut")
    for p, *_ in built:
        if abs(p["tilt"]) >= 1:
            b.call({"op": "exec", "code": HINGE.format(name=p["name"], deg=min(120.0, abs(float(p["tilt"]))))})
    if built:
        b.call({"op": "exec", "code": GROUND})
    return problems


def attempt(client: ChatClient, task: str, work, seed: int, think: bool = False) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    msgs = [{"role": "user", "content": f"{TASKS[task]}\n\n{COMMON}\n\n{GUIDE}{json.dumps(EXAMPLE, ensure_ascii=False)}"}]
    trace, tokens, problems, asks, model_s = [], 0, [], 0, 0.0
    with Blender() as b:
        for asks in (1, 2):
            comp = client.chat(msgs, max_tokens=12000 if think else 4096, temperature=0.6, seed=seed + asks,
                               reasoning="on" if think else "off",
                               response_format={"type": "json_schema", "json_schema": {"name": "parts", "schema": SCHEMA}},
                               deadline=time.perf_counter() + 600)
            tokens += comp.output_tokens or 0
            model_s += comp.total_s or 0
            try:
                parts = json.loads(comp.content)["parts"]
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
    score, notes = GRADERS[task](scene["objects"])
    return {"score": score, "notes": notes, "objects": len(scene["objects"]), "asks": asks, "tokens": tokens,
            "model_seconds": round(model_s, 1), "open_problems": problems}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3-4b", "phi-4-mini"])
    ap.add_argument("--tasks", nargs="+", default=["snowman", "chest"])
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--think", action="store_true", help="let the model reason before it answers")
    a = ap.parse_args()
    out = HERE / "blueprint-results.jsonl"
    old = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    done = {(r["model"], r["task"], r["seed"], r["version"], r.get("think", False)) for r in old}
    cfg = load_config()
    cfg["server"]["cache_ram_mb"] = 0
    for name in a.models:
        # Same flags as `bench run`. Models with an n-gram table (Qwen4) keep it on the SSD: mmap plus lazy mode.
        model = gguf.inspect(MODELS[name]["path"]).to_dict()
        ctx = 2 * CTX if a.think else CTX
        need, avail = ram_need_mb(model, False, cfg, ctx) + BLENDER_MB, system.mem_available_mb() or 0
        if need > avail:
            print(f"{name}: übersprungen, zu wenig freier Speicher ({avail / 1024:.1f} GB frei, "
                  f"etwa {need / 1024:.1f} GB nötig)", flush=True)
            continue
        srv = server_args(model, cfg, None, ctx, False)
        with LlamaServer(str(LLAMA), srv, HERE / f"server-blueprint-{name}.log") as server:
            client = ChatClient(server.base_url, server.api_key, timeout_s=600)
            memory = server.memory_report()  # model, KV cache and compute buffers as llama-server allocated them
            print(f"{name}: Speicher {memory}", flush=True)
            for task in a.tasks:
                for seed in range(42, 42 + a.reps):
                    if (name, task, seed, VERSION, a.think) in done:
                        continue
                    work, t0 = HERE / "work" / f"{name}-{task}-blueprint{VERSION}{'-think' if a.think else ''}-{seed}", time.perf_counter()
                    try:
                        res = attempt(client, task, work, seed, a.think)
                    except Exception as exc:  # noqa: BLE001 - record, go on
                        res = {"score": 0.0, "notes": [f"Fehler: {type(exc).__name__}: {str(exc)[:200]}"], "error": True}
                    rec = {"model": name, "task": task, "bench": "blueprint", "version": VERSION, "seed": seed, "ctx": ctx, "think": a.think, "memory": memory,
                           "seconds": round(time.perf_counter() - t0, 1), **res, "work": str(work.relative_to(HERE))}
                    with open(out, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    print(f"{name:14s} {task:8s} seed {seed}: {rec['score']:5.1f} asks {res.get('asks')} "
                          f"tokens {res.get('tokens')} {rec['seconds']} s · {'; '.join(res['notes'])[:150]}", flush=True)
            client.close()
        time.sleep(20)


if __name__ == "__main__":
    main()
