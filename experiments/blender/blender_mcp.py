"""MCP server for the Blender experiment: one sandboxed headless Blender per session.

  python blender_mcp.py --workdir DIR --bench raw|narrow [--no-look]

raw:    run_bpy(code)                    the model writes bpy code itself
narrow: add_shape, transform, set_color, boolean, parent, delete
both:   list_scene, look (render + scene text; omitted with --no-look), submit_work
Gesperrt: generation, asset import, cloud rendering (there are no such tools here).
"""

from __future__ import annotations

import argparse
import inspect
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
ap.add_argument("--size-param", choices=["size", "diameter", "radius"], default="size")
ap.add_argument("--place", choices=["off", "on", "v2"], default="off",
                help="narrow: relative placement tool; v2: side is required, plus move_by")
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
    Kind = Literal["cube", "sphere", "cylinder", "cone", "torus", "plane"]
    # The three schemas differ only in name and meaning of the size parameter; the worker always gets
    # the full extent.
    SHAPE_DOC = """Fügt eine Grundform hinzu. location = Mittelpunkt [x, y, z] in Metern (Boden z = 0, -y = vorn zur
        Kamera). {size}, gemessen VOR der Drehung. rotation in Grad [x, y, z].
        color als Hex '#ff8800'. Kegel und Zylinder stehen ohne Drehung senkrecht (Höhe = {height}).
        Beispiel Karottennase nach vorn: kind 'cone', {example}, rotation [90, 0, 0]."""
    MOVE_DOC = "Verschiebt, skaliert ({what} in Metern) oder dreht (Grad) ein Objekt."

    def _add(kind, name, location, size, rotation, color) -> str:
        return _call({"op": "tool", "name": "add_shape", "args": {"kind": kind, "name": name, "location": location,
                                                                  "size": size, "rotation": rotation or [0, 0, 0],
                                                                  "color": color}})

    def _move(name, location, size, rotation) -> str:
        args = {"name": name, **({"location": location} if location else {}), **({"size": size} if size else {}),
                **({"rotation": rotation} if rotation else {})}
        return _call({"op": "tool", "name": "transform", "args": args})

    if opts.size_param == "size":
        def add_shape(kind: Kind, name: str, location: list[float], size: list[float],
                      rotation: list[float] | None = None, color: str | None = None) -> str:
            return _add(kind, name, location, size, rotation, color)

        def transform(name: str, location: list[float] | None = None, size: list[float] | None = None,
                      rotation: list[float] | None = None) -> str:
            return _move(name, location, size, rotation)
        words = {"size": "size = volle Ausdehnung [x, y, z] in Metern", "height": "size[2]",
                 "example": "size [0.08, 0.08, 0.25]"}
        what = "volle Ausdehnung"
    elif opts.size_param == "diameter":
        def add_shape(kind: Kind, name: str, location: list[float], diameter: list[float],
                      rotation: list[float] | None = None, color: str | None = None) -> str:
            return _add(kind, name, location, diameter, rotation, color)

        def transform(name: str, location: list[float] | None = None, diameter: list[float] | None = None,
                      rotation: list[float] | None = None) -> str:
            return _move(name, location, diameter, rotation)
        words = {"size": "diameter = Durchmesser [x, y, z] in Metern", "height": "diameter[2]",
                 "example": "diameter [0.08, 0.08, 0.25]"}
        what = "Durchmesser"
    else:
        def add_shape(kind: Kind, name: str, location: list[float], radius: list[float],
                      rotation: list[float] | None = None, color: str | None = None) -> str:
            return _add(kind, name, location, [2 * v for v in radius], rotation, color)

        def transform(name: str, location: list[float] | None = None, radius: list[float] | None = None,
                      rotation: list[float] | None = None) -> str:
            return _move(name, location, [2 * v for v in radius] if radius else None, rotation)
        words = {"size": "radius = Abstand von der Mitte bis zur Außenseite [x, y, z] in Metern",
                 "height": "2 × radius[2]", "example": "radius [0.04, 0.04, 0.125]"}
        what = "Radius"
    add_shape.__doc__ = inspect.cleandoc(SHAPE_DOC.format(**words))
    transform.__doc__ = MOVE_DOC.format(what=what)
    mcp.tool()(add_shape)
    mcp.tool()(transform)

    if opts.place == "v2":
        @mcp.tool()
        def place(name: str, target: str, side: Literal["top", "bottom", "front", "back", "left", "right"],
                  offset: list[float] | None = None) -> str:
            """Setzt das Objekt name so an target, dass sich beide berühren. Du musst die Position nicht ausrechnen.
            side ist die Seite von target, an die es kommt: front = -y (Gesicht), back = +y, left = -x, right = +x,
            top = oben drauf. target 'ground' mit side 'top' stellt es auf den Boden. offset [x, y, z] in Metern
            verschiebt es seitlich von der Mitte von target aus.
            Beispiel linkes Auge vorn am Kopf: name 'auge_links', target 'kopf', side 'front', offset [-0.08, 0, 0.06].
            Reihenfolge: erst drehen, dann setzen. Von unten nach oben, erst target, dann die Teile daran."""
            return _call({"op": "tool", "name": "place", "args": {"name": name, "target": target, "side": side,
                                                                  "offset": offset}})

        @mcp.tool()
        def move_by(name: str, by: list[float]) -> str:
            """Verschiebt ein Objekt um [x, y, z] Meter von seiner jetzigen Position aus.
            (transform mit location setzt dagegen eine feste Position in der Szene.)"""
            return _call({"op": "tool", "name": "move_by", "args": {"name": name, "by": by}})

    if opts.place == "on":
        @mcp.tool()
        def place(name: str, target: str, side: Literal["top", "bottom", "front", "back", "left", "right"] = "top",
                  offset: list[float] | None = None) -> str:
            """Setzt das Objekt name so an target, dass sich beide berühren. Du musst die Position nicht ausrechnen.
            side: Seite von target (front = -y, back = +y, left = -x, right = +x). target 'ground' stellt es auf den
            Boden. offset [x, y, z] in Metern verschiebt es seitlich von der Mitte von target aus.
            Beispiel linkes Auge vorn am Kopf: name 'auge_links', target 'kopf', side 'front', offset [-0.08, 0, 0.06].
            Reihenfolge: von unten nach oben, erst target setzen, dann die Teile daran."""
            return _call({"op": "tool", "name": "place", "args": {"name": name, "target": target, "side": side,
                                                                  "offset": offset}})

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
