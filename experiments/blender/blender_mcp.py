"""MCP server for the Blender experiment: one sandboxed headless Blender per session.

  python blender_mcp.py --workdir DIR --bench raw|narrow [--no-look]

raw:    run_bpy(code)                    the model writes bpy code itself
narrow: add_shape, transform, set_color, boolean, parent, delete
both:   list_scene, look (render + scene text; omitted with --no-look), submit_work
Gesperrt: generation, asset import, cloud rendering (there are no such tools here).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).parent))

try:  # mcp 2.x
    from mcp.server.mcpserver import Image  # noqa: E402
    from mcp.server.mcpserver import MCPServer as FastMCP  # noqa: E402
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP, Image  # noqa: E402

from host import Blender  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--workdir", required=True)
ap.add_argument("--bench", choices=["raw", "narrow"], required=True)
ap.add_argument("--no-look", action="store_true")
opts = ap.parse_args()
WORK = Path(opts.workdir)
WORK.mkdir(parents=True, exist_ok=True)
blender = Blender().start()
mcp = FastMCP("atelier-blender")
looks = {"n": 0}


def _call(cmd: dict) -> str:
    res = blender.call(cmd)
    return json.dumps(res, ensure_ascii=False)


def _scene_text() -> str:
    objs = blender.call({"op": "scene"}).get("objects", [])
    if not objs:
        return "Szene ist leer."
    lines = []
    for o in objs:
        c = o["center"]
        s = o["size"]
        col = "#%02x%02x%02x" % tuple(int(v * 255) for v in o["color"]) if o["color"] else "ohne Farbe"
        lines.append(f"- {o['name']} ({o['kind']}): Mitte x={c[0]:.2f} y={c[1]:.2f} z={c[2]:.2f}, "
                     f"Größe {s[0]:.2f}×{s[1]:.2f}×{s[2]:.2f}, unten z={o['bbox_min'][2]:.2f}, oben z={o['bbox_max'][2]:.2f}, "
                     f"{col}" + (f", Eltern {o['parent']}" if o["parent"] else ""))
    return "\n".join(lines)


if opts.bench == "raw":
    @mcp.tool()
    def run_bpy(code: str) -> str:
        """Führt Python-Code in Blender aus (bpy, math und mathutils.Vector sind importiert).
        Einheiten: Meter. Boden ist z = 0, +y zeigt nach hinten, -y nach vorn zur Kamera.
        Gibt Fehler oder print-Ausgaben zurück."""
        return _call({"op": "exec", "code": code})
else:
    @mcp.tool()
    def add_shape(kind: Literal["cube", "sphere", "cylinder", "cone", "torus", "plane"], name: str,
                  location: list[float], size: list[float], rotation: list[float] | None = None,
                  color: str | None = None) -> str:
        """Fügt eine Grundform hinzu. location = Mittelpunkt [x, y, z] in Metern (Boden z = 0, -y = vorn zur
        Kamera). size = volle Ausdehnung [x, y, z] in Metern, gemessen VOR der Drehung. rotation in Grad [x, y, z].
        color als Hex '#ff8800'. Kegel und Zylinder stehen ohne Drehung senkrecht (Höhe = size[2]).
        Beispiel Karottennase nach vorn: kind 'cone', size [0.08, 0.08, 0.25], rotation [90, 0, 0]."""
        return _call({"op": "tool", "name": "add_shape", "args": {"kind": kind, "name": name, "location": location,
                                                                  "size": size, "rotation": rotation or [0, 0, 0],
                                                                  "color": color}})

    @mcp.tool()
    def transform(name: str, location: list[float] | None = None, size: list[float] | None = None,
                  rotation: list[float] | None = None) -> str:
        """Verschiebt, skaliert (volle Ausdehnung in Metern) oder dreht (Grad) ein Objekt."""
        args = {"name": name, **({"location": location} if location else {}), **({"size": size} if size else {}),
                **({"rotation": rotation} if rotation else {})}
        return _call({"op": "tool", "name": "transform", "args": args})

    @mcp.tool()
    def set_color(name: str, color: str) -> str:
        """Setzt die Farbe eines Objekts (Hex wie '#8b5a2b')."""
        return _call({"op": "tool", "name": "set_color", "args": {"name": name, "color": color}})

    @mcp.tool()
    def boolean(target: str, cutter: str, operation: Literal["difference", "union", "intersect"] = "difference") -> str:
        """Boolesche Operation: verändert target mit cutter, cutter wird danach gelöscht.
        difference schneidet cutter aus target heraus (z. B. eine Truhe aushöhlen)."""
        return _call({"op": "tool", "name": "boolean", "args": {"target": target, "cutter": cutter,
                                                                "operation": operation}})

    @mcp.tool()
    def parent(child: str, parent: str) -> str:
        """Hängt child an parent (child bewegt sich dann mit)."""
        return _call({"op": "tool", "name": "parent", "args": {"child": child, "parent": parent}})

    @mcp.tool()
    def delete(name: str) -> str:
        """Löscht ein Objekt."""
        return _call({"op": "tool", "name": "delete", "args": {"name": name}})


@mcp.tool()
def list_scene() -> str:
    """Listet alle Objekte mit Mitte, Größe, Unter- und Oberkante (z) und Farbe."""
    return _scene_text()


if not opts.no_look:
    @mcp.tool()
    def look(view: Literal["iso", "front", "side", "top"] = "iso") -> list:
        """Rendert die Szene und gibt das Bild zurück, dazu die Objektliste als Text.
        Nutze es, um dein Werk zu prüfen und Fehler zu korrigieren."""
        looks["n"] += 1
        path = WORK / f"look-{looks['n']:02d}-{view}.png"
        blender.call({"op": "render", "path": str(path), "size": 384, "view": view})
        return [Image(data=path.read_bytes(), format="png"), _scene_text()]


@mcp.tool()
def submit_work(title: str = "") -> str:
    """Gibt das fertige Werk ab. Danach ist der Auftrag beendet. Ohne submit_work zählt nichts."""
    objs = blender.call({"op": "scene"}).get("objects", [])
    (WORK / "scene.json").write_text(json.dumps({"title": title, "objects": objs}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    for view in ("iso", "front"):
        blender.call({"op": "render", "path": str(WORK / f"final-{view}.png"), "size": 512, "view": view})
    return json.dumps({"ok": True, "objects": len(objs)})


if __name__ == "__main__":
    try:
        mcp.run("stdio")
    finally:
        blender.stop()
