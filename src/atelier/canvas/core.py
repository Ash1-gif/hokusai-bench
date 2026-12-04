"""The pixel canvas: pure Python + Pillow, no window. Same behaviour on Linux, Windows and macOS.

Pixels are stored as palette characters ("." = transparent), so models without vision can
read and write the whole grid as text. Every change bumps `revision` and notifies listeners
(the live easel).
"""

from __future__ import annotations

import io
import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from PIL import Image

from atelier import pixel

MAX_SIZE = 128


class CanvasError(ValueError):
    pass


@dataclass
class Layer:
    name: str
    rows: list[list[str]]
    visible: bool = True


@dataclass
class Canvas:
    width: int = 16
    height: int = 16
    palette: dict[str, str | None] = field(default_factory=lambda: dict(pixel.WATER_PALETTE))
    frames: list[list[Layer]] = field(default_factory=list)
    frame: int = 0
    layer: int = 0
    revision: int = 0
    listeners: list[Callable[["Canvas"], None]] = field(default_factory=list, repr=False)
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    history: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.frames:
            self.frames = [[self._blank("Ebene 1")]]

    # -- basics ------------------------------------------------------------------------------
    def _blank(self, name: str) -> Layer:
        return Layer(name, [[pixel.TRANSPARENT] * self.width for _ in range(self.height)])

    @property
    def cur(self) -> Layer:
        return self.frames[self.frame][self.layer]

    def _changed(self, what: str) -> None:
        self.revision += 1
        self.history.append(what)
        for fn in list(self.listeners):
            try:
                fn(self)
            except Exception:  # a broken listener must never break drawing
                pass

    def _color(self, c: str) -> str:
        if not isinstance(c, str) or len(c) != 1:
            raise CanvasError(f"Farbe muss ein einzelnes Palettenzeichen sein, nicht {c!r}")
        if c not in self.palette:
            raise CanvasError(f"Farbe '{c}' nicht in der Palette {''.join(self.palette)}")
        return c

    def _put(self, x: int, y: int, c: str) -> bool:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.cur.rows[y][x] = c
            return True
        return False

    # -- tools -------------------------------------------------------------------------------
    def new_canvas(self, width: int, height: int) -> dict[str, Any]:
        if not (1 <= width <= MAX_SIZE and 1 <= height <= MAX_SIZE):
            raise CanvasError(f"Größe muss zwischen 1 und {MAX_SIZE} liegen")
        with self.lock:
            self.width, self.height = int(width), int(height)
            self.frames = [[self._blank("Ebene 1")]]
            self.frame = self.layer = 0
            self._changed(f"new_canvas {width}×{height}")
            return self.info()

    def set_palette(self, colors: dict[str, str]) -> dict[str, Any]:
        pal: dict[str, str | None] = {pixel.TRANSPARENT: None}
        for ch, hexv in colors.items():
            if len(ch) != 1 or ch == pixel.TRANSPARENT:
                raise CanvasError(f"Ungültiges Palettenzeichen {ch!r}")
            if not (isinstance(hexv, str) and len(hexv.lstrip("#")) == 6):
                raise CanvasError(f"Ungültige Farbe {hexv!r} (erwartet #rrggbb)")
            pal[ch] = "#" + hexv.lstrip("#").lower()
        with self.lock:
            self.palette = pal
            self._changed("set_palette")
            return {"palette": self.palette}

    def draw_pixel_map(self, grid: list[str] | str) -> dict[str, Any]:
        rows = grid.splitlines() if isinstance(grid, str) else list(grid)
        rows = [r.replace(" ", "") for r in rows if r.strip()]
        if not rows:
            raise CanvasError(f"Raster ist leer: {self.height} Zeilen mit je {self.width} Zeichen erwartet")
        adjusted = [f"Zeile {i}: {len(r)} Zeichen" for i, r in enumerate(rows[:self.height]) if len(r) != self.width]
        if len(rows) != self.height:
            adjusted.append(f"{len(rows)} statt {self.height} Zeilen")
        rows = pixel.normalize(rows, self.width, self.height)  # pad with '.', cut what is too long
        bad = sorted({c for r in rows for c in r if c not in self.palette})
        if bad:
            raise CanvasError(f"Zeichen nicht in der Palette: {''.join(bad)}")
        with self.lock:
            unchanged = ["".join(r) for r in self.cur.rows] == rows
            self.cur.rows = [list(r) for r in rows]
            self._changed("draw_pixel_map")
            filled = sum(c != pixel.TRANSPARENT for r in rows for c in r)
            out: dict[str, Any] = {"ok": True, "revision": self.revision, "filled_pixels": filled}
            if adjusted:
                out["adjusted"] = (f"Auf {self.width}×{self.height} angepasst (mit '.' aufgefüllt oder gekürzt): "
                                   + ", ".join(adjusted) + ". Prüfe das Ergebnis mit get_pixel_map oder check.")
            if unchanged and filled:
                out["hint"] = ("Bild unverändert: dasselbe Raster wie vorher. Prüfe es mit check() und rufe "
                               "submit_work auf, wenn du zufrieden bist.")
            if filled == 0:
                out["hint"] = "Das Raster ist leer: nur '.' (transparent). Nutze Palettenzeichen wie K, B, L."
            return out

    def get_pixel_map(self, composite: bool = True) -> list[str]:
        with self.lock:
            grid = self.composite() if composite else self.cur.rows
            return ["".join(r) for r in grid]

    def draw_pixels(self, pixels: list[dict[str, Any]]) -> dict[str, Any]:
        with self.lock:
            n = sum(self._put(int(p["x"]), int(p["y"]), self._color(p["color"])) for p in pixels)
            self._changed(f"draw_pixels {n}")
            return {"drawn": n}

    def line(self, x0: int, y0: int, x1: int, y1: int, color: str) -> dict[str, Any]:
        c = self._color(color)
        with self.lock:
            dx, dy = abs(x1 - x0), -abs(y1 - y0)
            sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
            err, n = dx + dy, 0
            while True:
                n += self._put(x0, y0, c)
                if x0 == x1 and y0 == y1:
                    break
                e2 = 2 * err
                if e2 >= dy:
                    err += dy
                    x0 += sx
                if e2 <= dx:
                    err += dx
                    y0 += sy
            self._changed("line")
            return {"drawn": n}

    def rect(self, x: int, y: int, w: int, h: int, color: str, filled: bool = True) -> dict[str, Any]:
        c = self._color(color)
        with self.lock:
            n = 0
            for yy in range(y, y + h):
                for xx in range(x, x + w):
                    if filled or yy in (y, y + h - 1) or xx in (x, x + w - 1):
                        n += self._put(xx, yy, c)
            self._changed("rect")
            return {"drawn": n}

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, color: str, filled: bool = True) -> dict[str, Any]:
        c = self._color(color)
        if rx <= 0 or ry <= 0:
            raise CanvasError("Radien müssen größer als 0 sein")
        with self.lock:
            inside = [[((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0 for x in range(self.width)]
                      for y in range(self.height)]
            n = 0
            for y in range(self.height):
                for x in range(self.width):
                    if not inside[y][x]:
                        continue
                    edge = any(not (0 <= y + dy < self.height and 0 <= x + dx < self.width) or not inside[y + dy][x + dx]
                               for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                    if filled or edge:
                        n += self._put(x, y, c)
            self._changed("ellipse")
            return {"drawn": n}

    def fill(self, x: int, y: int, color: str) -> dict[str, Any]:
        c = self._color(color)
        with self.lock:
            if not (0 <= x < self.width and 0 <= y < self.height):
                raise CanvasError("Startpunkt außerhalb der Leinwand")
            target = self.cur.rows[y][x]
            if target == c:
                return {"filled": 0}
            stack, n = [(x, y)], 0
            while stack:
                px, py = stack.pop()
                if 0 <= px < self.width and 0 <= py < self.height and self.cur.rows[py][px] == target:
                    self.cur.rows[py][px] = c
                    n += 1
                    stack += [(px + 1, py), (px - 1, py), (px, py + 1), (px, py - 1)]
            self._changed("fill")
            return {"filled": n}

    def mirror(self, axis: str = "x", source: str = "left") -> dict[str, Any]:
        """Copy one half onto the other: axis x (left→right or right→left), axis y (top→bottom)."""
        with self.lock:
            rows = self.cur.rows
            if axis == "x":
                for row in rows:
                    for x in range(self.width // 2):
                        if source == "left":
                            row[self.width - 1 - x] = row[x]
                        else:
                            row[x] = row[self.width - 1 - x]
            elif axis == "y":
                for y in range(self.height // 2):
                    if source in ("top", "left"):
                        rows[self.height - 1 - y] = list(rows[y])
                    else:
                        rows[y] = list(rows[self.height - 1 - y])
            else:
                raise CanvasError("axis muss 'x' oder 'y' sein")
            self._changed(f"mirror {axis}")
            return {"ok": True}

    def build_creature(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Draw a whole creature from named parts (see canvas/creature.py) onto the current layer."""
        from atelier.canvas import creature

        grid, notes = creature.render(spec, self.width, self.height)
        bad = sorted({c for r in grid for c in r if c not in self.palette})
        if bad:
            raise CanvasError(f"Farben nicht in der Palette: {''.join(bad)} (Palette 'monster' nötig)")
        with self.lock:
            self.cur.rows = [list(r) for r in grid]
            self._changed("build_creature")
            g = pixel.grade_grid(grid, self.width, self.height, self.palette)
            out: dict[str, Any] = {"ok": True, "revision": self.revision, "teile": creature.describe(spec),
                                   "check_score": g.score}
            if notes:
                out["hinweise"] = notes
            out["weiter"] = ("Bild steht. Fehlt ein Merkmal des Auftrags, rufe build_creature mit geänderten Teilen "
                             "erneut auf (ersetzt das Bild). Sonst submit_work.")
            return out

    def outline(self, color: str) -> dict[str, Any]:
        """Draw an outline around everything that is not transparent (outside pixels only)."""
        c = self._color(color)
        with self.lock:
            g = self.cur.rows
            filled = [[ch != pixel.TRANSPARENT for ch in row] for row in g]
            n = 0
            for y in range(self.height):
                for x in range(self.width):
                    if filled[y][x]:
                        continue
                    if any(0 <= y + dy < self.height and 0 <= x + dx < self.width and filled[y + dy][x + dx]
                           for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                        g[y][x] = c
                        n += 1
            self._changed("outline")
            return {"drawn": n}

    def clear(self) -> dict[str, Any]:
        with self.lock:
            self.frames[self.frame][self.layer] = self._blank(self.cur.name)
            self._changed("clear")
            return {"ok": True}

    # -- layers & frames ---------------------------------------------------------------------
    def layers(self, action: str = "list", name: str | None = None, index: int | None = None) -> dict[str, Any]:
        with self.lock:
            stack = self.frames[self.frame]
            if action == "add":
                stack.append(self._blank(name or f"Ebene {len(stack) + 1}"))
                self.layer = len(stack) - 1
            elif action == "select":
                if index is None or not 0 <= index < len(stack):
                    raise CanvasError("ungültiger Ebenen-Index")
                self.layer = index
            elif action == "toggle":
                stack[index if index is not None else self.layer].visible ^= True
            elif action == "delete":
                if len(stack) == 1:
                    raise CanvasError("die letzte Ebene kann nicht gelöscht werden")
                stack.pop(index if index is not None else self.layer)
                self.layer = min(self.layer, len(stack) - 1)
            elif action != "list":
                raise CanvasError("action: list | add | select | toggle | delete")
            if action != "list":
                self._changed(f"layers {action}")
            return {"layers": [{"index": i, "name": l.name, "visible": l.visible} for i, l in enumerate(stack)],
                    "current": self.layer}

    def shift(self, dx: int = 0, dy: int = 0) -> dict[str, Any]:
        """Move the current layer by dx/dy pixels; what leaves the canvas is cut off."""
        dx, dy = int(dx), int(dy)
        if abs(dx) >= self.width or abs(dy) >= self.height:
            raise CanvasError("Verschiebung größer als die Leinwand")
        with self.lock:
            src = self.cur.rows
            out = [[pixel.TRANSPARENT] * self.width for _ in range(self.height)]
            for y in range(self.height):
                for x in range(self.width):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < self.width and 0 <= ny < self.height:
                        out[ny][nx] = src[y][x]
            self.cur.rows = out
            self._changed(f"shift {dx},{dy}")
            return {"ok": True}

    def frames_tool(self, action: str = "list", index: int | None = None) -> dict[str, Any]:
        with self.lock:
            if action == "add":
                self.frames.append([Layer(l.name, [list(r) for r in l.rows], l.visible) for l in self.frames[self.frame]])
                self.frame = len(self.frames) - 1
            elif action == "select":
                if index is None or not 0 <= index < len(self.frames):
                    raise CanvasError("ungültiger Frame-Index")
                self.frame = index
                self.layer = min(self.layer, len(self.frames[index]) - 1)
            elif action == "delete":
                if len(self.frames) == 1:
                    raise CanvasError("der letzte Frame kann nicht gelöscht werden")
                i = self.frame if index is None else index
                if not 0 <= i < len(self.frames):
                    raise CanvasError("ungültiger Frame-Index")
                self.frames.pop(i)
                self.frame = min(self.frame, len(self.frames) - 1)
                self.layer = min(self.layer, len(self.frames[self.frame]) - 1)
            elif action != "list":
                raise CanvasError("action: list | add | select | delete")
            if action != "list":
                self._changed(f"frames {action}")
            return {"frames": len(self.frames), "current": self.frame}

    # -- output ------------------------------------------------------------------------------
    def composite(self, frame: int | None = None) -> list[list[str]]:
        stack = self.frames[self.frame if frame is None else frame]
        out = [[pixel.TRANSPARENT] * self.width for _ in range(self.height)]
        for layer in stack:
            if not layer.visible:
                continue
            for y in range(self.height):
                for x in range(self.width):
                    if layer.rows[y][x] != pixel.TRANSPARENT:
                        out[y][x] = layer.rows[y][x]
        return out

    def image(self, frame: int | None = None, scale: int = 1) -> Image.Image:
        grid = ["".join(r) for r in self.composite(frame)]
        return Image.open(io.BytesIO(pixel.render(grid, self.palette, scale)))

    def png(self, scale: int = 1, frame: int | None = None) -> bytes:
        return pixel.render(["".join(r) for r in self.composite(frame)], self.palette, scale)

    def export(self, fmt: str = "png", scale: int = 1) -> bytes:
        with self.lock:
            if fmt == "png":
                return self.png(scale)
            imgs = [self.image(i, scale) for i in range(len(self.frames))]
            buf = io.BytesIO()
            if fmt == "spritesheet":
                sheet = Image.new("RGBA", (imgs[0].width * len(imgs), imgs[0].height), (0, 0, 0, 0))
                for i, im in enumerate(imgs):
                    sheet.paste(im, (i * im.width, 0))
                sheet.save(buf, "PNG")
            elif fmt == "gif":
                imgs[0].save(buf, "GIF", save_all=True, append_images=imgs[1:], duration=150, loop=0, disposal=2)
            else:
                raise CanvasError("Format: png | spritesheet | gif")
            return buf.getvalue()

    def check(self, outline: str = "K", symmetric: bool = True) -> dict[str, Any]:
        grid = self.get_pixel_map()
        g = pixel.grade_grid(grid, self.width, self.height, self.palette, outline=outline, symmetric=symmetric)
        out: dict[str, Any] = {"score": g.score, "parts": g.parts, "notes": g.notes}
        out["hint"] = ("Gut. Wenn du zufrieden bist, rufe submit_work auf." if g.score >= 70
                       else "Verbessere das Bild (siehe notes) und prüfe erneut.")
        return out

    def all_frames(self) -> list[list[str]]:
        """Every frame as text grid (visible layers combined)."""
        with self.lock:
            return [["".join(r) for r in self.composite(i)] for i in range(len(self.frames))]

    def check_animation(self, frames: int = 4, outline: str = "K", symmetric: bool = False) -> dict[str, Any]:
        from atelier import animation

        res = animation.grade(self.all_frames(), self.width, self.height, self.palette,
                              frames_wanted=int(frames), outline=outline, symmetric=symmetric)
        hint = ("Gut. Wenn du zufrieden bist, rufe submit_work auf." if res["score"] >= 70
                else "Verbessere die Animation (siehe notes) und prüfe erneut.")
        return {"score": res["score"], "parts": res["parts"], "notes": res["notes"],
                "steps": res["diffs"], "hint": hint}

    def info(self) -> dict[str, Any]:
        return {"width": self.width, "height": self.height, "palette": self.palette,
                "frames": len(self.frames), "layers": len(self.frames[self.frame]), "revision": self.revision}

    def state(self) -> dict[str, Any]:
        """For the live easel."""
        return {**self.info(), "grid": self.get_pixel_map(), "last": self.history[-1] if self.history else None,
                "steps": len(self.history)}
