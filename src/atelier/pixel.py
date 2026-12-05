"""Pixel grids: parsing, rendering and the raster grader (also used by the canvas check() tool)."""

from __future__ import annotations

import io
import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

TRANSPARENT = "."

# Fixed task palette (Suite B and the canvas default). Char -> RGB hex.
WATER_PALETTE = {
    ".": None,          # transparent
    "K": "#1a1c2c",     # outline
    "D": "#29366f",     # dark blue
    "B": "#3b5dc9",     # blue
    "L": "#41a6f6",     # light blue
    "C": "#73eff7",     # cyan
    "W": "#f4f4f4",     # white
    "R": "#b13e53",     # red (eyes, mouth)
}


# Larger palette for creature sprites (game monsters): the water colors plus warm, green and neutral tones.
MONSTER_PALETTE = {
    **WATER_PALETTE,
    "O": "#ef7d57",     # orange
    "Y": "#ffcd75",     # yellow
    "G": "#38b764",     # green
    "H": "#257179",     # dark green / teal
    "N": "#8b5a3c",     # brown
    "P": "#5d275d",     # purple
    "A": "#94b0c2",     # light grey
    "S": "#f4a6c0",     # pink
}

PALETTES = {"water": WATER_PALETTE, "monster": MONSTER_PALETTE}


def get_palette(name: str | None) -> dict[str, Any]:
    try:
        return PALETTES[name or "water"]
    except KeyError:
        raise ValueError(f"Unbekannte Palette '{name}' (bekannt: {', '.join(PALETTES)})") from None


def hex_to_rgba(value: str | None) -> tuple[int, int, int, int]:
    if not value:
        return (0, 0, 0, 0)
    v = value.lstrip("#")
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), 255)


def extract_grid(text: str, width: int, palette: dict[str, Any]) -> list[str] | None:
    """Find the pixel grid in a model answer: prefer code blocks, else the longest run of grid-like lines."""
    candidates: list[list[str]] = []
    for block in re.findall(r"```[^\n]*\n(.*?)```", text, re.S):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if lines:
            candidates.append(lines)
    allowed = set(palette) | {" "}
    run: list[str] = []
    for line in text.splitlines() + [""]:
        s = line.strip().replace(" ", "")
        if s and len(s) >= width // 2 and sum(c in allowed for c in s) / len(s) > 0.8:
            run.append(s)
        else:
            if len(run) >= 4:
                candidates.append(run)
            run = []
    if not candidates:
        return None

    def quality(lines: list[str]) -> tuple[int, int]:
        good = sum(1 for ln in lines if len(ln.replace(" ", "")) == width)
        return (good, -abs(len(lines) - width))

    best = max(candidates, key=quality)
    return [ln.replace(" ", "") for ln in best]


def normalize(grid: list[str], width: int, height: int) -> list[str]:
    rows = [(r + TRANSPARENT * width)[:width] for r in grid[:height]]
    rows += [TRANSPARENT * width] * (height - len(rows))
    return rows


def render(grid: list[str], palette: dict[str, Any], scale: int = 1) -> bytes:
    h = len(grid)
    w = max((len(r) for r in grid), default=0)
    img = Image.new("RGBA", (max(w, 1), max(h, 1)), (0, 0, 0, 0))
    px = img.load()
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            if ch in palette:
                px[x, y] = hex_to_rgba(palette[ch])
            else:
                px[x, y] = (255, 0, 255, 255)  # off-palette: magenta
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@dataclass
class RasterGrade:
    score: float
    parts: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = ", ".join(f"{k} {v:.0f}" for k, v in self.parts.items())
        return parts + (" · " + "; ".join(self.notes) if self.notes else "")


def grade_grid(grid: list[str] | None, width: int, height: int, palette: dict[str, Any],
               outline: str = "K", symmetric: bool = True, symmetry: str = "color") -> RasterGrade:
    """Score 0-100: size 25, palette 20, symmetry 20, closed outline 20, clean pixels 15."""
    if not grid:
        return RasterGrade(0, notes=["kein Raster gefunden"])
    parts: dict[str, float] = {}
    notes: list[str] = []
    size_ok = len(grid) == height and all(len(r) == width for r in grid)
    parts["Größe"] = 25.0 if size_ok else 0.0
    if not size_ok:
        lens = sorted({len(r) for r in grid})
        span = f"{lens[0]}" if len(lens) == 1 else f"{lens[0]}–{lens[-1]}"
        notes.append(f"{len(grid)} Zeilen mit {span} Zeichen statt {height} × {width}")
    g = normalize(grid, width, height)

    cells = [c for row in g for c in row]
    in_pal = sum(c in palette for c in cells) / len(cells)
    parts["Palette"] = 20.0 * in_pal
    if in_pal < 1:
        notes.append(f"{sum(c not in palette for c in cells)} Pixel außerhalb der Palette")

    filled = [[c != TRANSPARENT for c in row] for row in g]
    n_filled = sum(map(sum, filled))
    coverage = n_filled / (width * height)
    if n_filled == 0:
        return RasterGrade(0, parts, notes + ["Raster ist leer"])

    if symmetric:
        if symmetry == "shape":  # lit sprites: compare the silhouette, not the colors
            same = sum(filled[y][x] == filled[y][width - 1 - x] for y in range(height) for x in range(width))
        else:
            same = sum(g[y][x] == g[y][width - 1 - x] for y in range(height) for x in range(width))
        sym = same / (width * height)
        parts["Symmetrie"] = 20.0 * max(0.0, (sym - 0.6) / 0.4)
    else:
        parts["Symmetrie"] = 20.0

    boundary = outlined = 0
    for y in range(height):
        for x in range(width):
            if not filled[y][x]:
                continue
            edge = any(
                not (0 <= y + dy < height and 0 <= x + dx < width) or not filled[y + dy][x + dx]
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1))
            )
            if edge:
                boundary += 1
                outlined += g[y][x] == outline
    outline_ratio = outlined / boundary if boundary else 0
    parts["Umriss"] = 20.0 * outline_ratio
    if outline_ratio < 0.9:
        notes.append(f"Umriss nur zu {outline_ratio:.0%} geschlossen")

    # Stray pixels and separate islands.
    seen = [[False] * width for _ in range(height)]
    components = 0
    stray = 0
    for y in range(height):
        for x in range(width):
            if filled[y][x] and not seen[y][x]:
                components += 1
                size = 0
                q = deque([(y, x)])
                seen[y][x] = True
                while q:
                    cy, cx = q.popleft()
                    size += 1
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < height and 0 <= nx < width and filled[ny][nx] and not seen[ny][nx]:
                                seen[ny][nx] = True
                                q.append((ny, nx))
                if size <= 2:
                    stray += size
    extra = max(0, components - 1)
    parts["Sauberkeit"] = max(0.0, 15.0 - 3.0 * stray - 3.0 * extra)
    if stray or extra:
        notes.append(f"{stray} Streupixel, {extra} zusätzliche Inseln")

    score = sum(parts.values())
    if not 0.15 <= coverage <= 0.85:
        score *= 0.5
        notes.append(f"Füllgrad {coverage:.0%} unplausibel")
    # A motif needs content inside the outline and some colors: an empty frame or a block of
    # outline color met every rule above and scored 100 (seen with qwen3-4b, 2026-12-04).
    inner = sum(1 for row in g for c in row if c not in (TRANSPARENT, outline))
    if inner / n_filled < 0.25:
        score *= 0.4
        notes.append(f"kaum Inhalt: {inner / n_filled:.0%} der Pixel sind mehr als Umriss")
    colors = len({c for row in g for c in row if c != TRANSPARENT})
    if colors < 3:
        score *= 0.7
        notes.append(f"nur {colors} Farbe(n)")
    return RasterGrade(round(score, 1), parts, notes)


def grade_motif(grid: list[str], width: int, height: int, type_colors: list[str] | None = None,
                outline: str = "K") -> RasterGrade:
    """Does it look like a creature of the asked type? Score 0-50, measured on the raster only:
    type colors 15, color variety 10, eyes 10, silhouette beyond a plain blob 15."""
    g = normalize(grid, width, height)
    filled = [(y, x) for y in range(height) for x in range(width) if g[y][x] != TRANSPARENT]
    parts: dict[str, float] = {}
    notes: list[str] = []
    if not filled:
        return RasterGrade(0, notes=["Raster ist leer"])
    inner = [g[y][x] for y, x in filled if g[y][x] != outline]
    counts: dict[str, int] = {}
    for c in inner:
        counts[c] = counts.get(c, 0) + 1

    # Type colors: share of the body (without outline and white) in the colors the task asks for.
    body = [c for c in inner if c != "W"]
    if type_colors:
        share = sum(c in type_colors for c in body) / len(body) if body else 0.0
        parts["Typfarben"] = 15.0 * min(1.0, share / 0.5)
        if share < 0.5:
            notes.append(f"Typfarben {''.join(type_colors)} nur {share:.0%} des Körpers")
    else:
        parts["Typfarben"] = 15.0

    # Variety: 3-5 colors besides the outline read as a designed sprite; 1 color is a blob.
    used = [c for c, n in counts.items() if n >= 2]
    k = len(used)
    parts["Farben"] = 10.0 if 3 <= k <= 9 else (5.0 if k in (2, 10) else 0.0)
    if not 3 <= k <= 9:
        notes.append(f"{k} Farben außer Umriss (gut: 3–9, mit Schattierung)")

    # Eyes: a white pixel next to a dark pupil, in the upper part, with a mirrored partner.
    ys = [y for y, _ in filled]
    xs = [x for _, x in filled]
    top, bottom = min(ys), max(ys)
    dark = {outline, "D", "P", "N", "H"}

    def eye(y: int, x: int) -> bool:
        if g[y][x] != "W" or y > top + 0.7 * (bottom - top):
            return False
        return any(0 <= y + dy < height and 0 <= x + dx < width and g[y + dy][x + dx] in dark
                   for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)))

    eyes = [(y, x) for y, x in filled if eye(y, x)]
    # Catch lights sit on the upper left of both eyes, so the right one is shifted; eyes grow with the canvas.
    tol = max(1, round(width / 32))
    paired = any(x < width / 2 and any(eye(y, width - 1 - x + d) for d in range(-tol, tol + 1)) for y, x in eyes)
    parts["Augen"] = 10.0 if paired else (5.0 if eyes else 0.0)
    if not paired:
        notes.append("keine zwei Augen (Weiß mit dunkler Pupille) erkannt")

    # Silhouette: overlap with the ellipse that fills the bounding box. A plain ball or box scores low.
    left, right = min(xs), max(xs)
    cy, cx = (top + bottom) / 2, (left + right) / 2
    ry, rx = (bottom - top + 1) / 2, (right - left + 1) / 2
    mask = {(y, x) for y, x in filled}
    ell = {(y, x) for y in range(top, bottom + 1) for x in range(left, right + 1)
           if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0}
    iou = len(mask & ell) / len(mask | ell) if mask | ell else 1.0
    parts["Form"] = 15.0 * max(0.0, min(1.0, (0.95 - iou) / 0.13))
    if iou > 0.88:
        notes.append(f"Silhouette fast nur eine Ellipse ({iou:.0%} Deckung)")
    return RasterGrade(round(sum(parts.values()), 1), parts, notes)
