"""Sprite animation (Suite D): grade a short frame loop and render it as sprite sheet and GIF.

A good loop shows the same character in every frame (same colors, similar size), moves a little
from frame to frame (not frozen, not a different picture) and returns smoothly to the first frame.
Pure Python + Pillow; the canvas tool check_animation and the grader use the same function.
"""

from __future__ import annotations

import io
from typing import Any

from PIL import Image

from atelier import pixel

# Share of changed pixels between neighbouring frames (relative to the drawn area, after the best
# small move) that counts as a calm shape change. Below and without a move: frozen; above: a new picture.
MOTION_LO, MOTION_HI, MOTION_MAX = 0.03, 0.45, 0.80


def frame_diff(a: list[str], b: list[str]) -> float:
    """Changed pixels / pixels drawn in either frame (0 = identical, 1 = nothing in common)."""
    union = changed = 0
    for ra, rb in zip(a, b):
        for ca, cb in zip(ra, rb):
            if ca != pixel.TRANSPARENT or cb != pixel.TRANSPARENT:
                union += 1
                changed += ca != cb
    return changed / union if union else 0.0


MAX_OFFSET = 2  # a move of up to 2 pixels counts as motion, not as a new picture


def _shifted(grid: list[str], dx: int, dy: int) -> list[str]:
    h, w = len(grid), len(grid[0]) if grid else 0
    out = []
    for y in range(h):
        sy = y - dy
        row = grid[sy] if 0 <= sy < h else pixel.TRANSPARENT * w
        out.append("".join(row[x - dx] if 0 <= x - dx < w else pixel.TRANSPARENT for x in range(w)))
    return out


def step(a: list[str], b: list[str]) -> tuple[float, tuple[int, int]]:
    """Shape change from frame a to b after the best move of up to MAX_OFFSET pixels, and that move.
    A sprite that only hops one pixel has shape change 0 and offset (0, -1)."""
    best = (frame_diff(a, b), (0, 0))
    for dy in range(-MAX_OFFSET, MAX_OFFSET + 1):
        for dx in range(-MAX_OFFSET, MAX_OFFSET + 1):
            if dx or dy:
                d = frame_diff(_shifted(a, dx, dy), b)
                if d < best[0] - 1e-9:
                    best = (d, (dx, dy))
    return best


def _motion_score(change: float, offset: tuple[int, int]) -> float:
    """1 for a visible but calm step (a move, or a small shape change), less when frozen or when the
    next frame looks like a different picture."""
    if change > MOTION_HI:
        return max(0.0, (MOTION_MAX - change) / (MOTION_MAX - MOTION_HI))
    if offset != (0, 0) or change >= MOTION_LO:
        return 1.0
    return change / MOTION_LO


def _is_still(change: float, offset: tuple[int, int]) -> bool:
    return offset == (0, 0) and change < MOTION_LO


def _colors(grid: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in grid:
        for c in row:
            if c != pixel.TRANSPARENT:
                out[c] = out.get(c, 0) + 1
    return out


def _same_character(a: list[str], b: list[str]) -> float:
    """Overlap of the color histograms (1 = same colors in the same amounts)."""
    ca, cb = _colors(a), _colors(b)
    total = max(sum(ca.values()), sum(cb.values()))
    if not total:
        return 0.0
    return sum(min(ca.get(k, 0), cb.get(k, 0)) for k in set(ca) | set(cb)) / total


def grade(frames: list[list[str]] | None, width: int, height: int, palette: dict[str, Any], *,
          frames_wanted: int = 4, outline: str = "K", symmetric: bool = False) -> dict[str, Any]:
    """Score 0-100: frame count 15, frame quality 35, motion 25, same character 15, smooth loop 10.
    Same character and loop are scaled by the motion share, so four identical frames stay at about 50."""
    if not frames:
        return {"score": 0.0, "parts": {}, "notes": ["keine Frames gefunden"], "diffs": []}
    frames = [pixel.normalize(f, width, height) for f in frames]
    parts: dict[str, float] = {}
    notes: list[str] = []
    n = len(frames)
    parts["Frames"] = 15.0 * min(n, frames_wanted) / frames_wanted
    if n != frames_wanted:
        notes.append(f"{n} Frame(s) statt {frames_wanted}")
    used = frames[:frames_wanted]
    quality = [pixel.grade_grid(f, width, height, palette, outline=outline, symmetric=symmetric).score
               for f in used]
    parts["Frame-Qualität"] = 35.0 * sum(quality) / len(quality) / 100
    weak = [i + 1 for i, q in enumerate(quality) if q < 60]
    if weak:
        notes.append(f"schwache Frames: {', '.join(map(str, weak))}")
    if len(used) < 2:
        parts.update({"Bewegung": 0.0, "Gleiche Figur": 0.0, "Schleife": 0.0})
        notes.append("nur ein Frame: keine Animation")
        return {"score": round(sum(parts.values()), 1), "parts": {k: round(v, 1) for k, v in parts.items()},
                "notes": notes, "diffs": []}
    steps = [step(used[i], used[i + 1]) for i in range(len(used) - 1)]
    motion = sum(_motion_score(*st) for st in steps) / len(steps)
    parts["Bewegung"] = 25.0 * motion
    if any(_is_still(*st) for st in steps):
        notes.append("mindestens zwei aufeinanderfolgende Frames sind (fast) gleich")
    if any(c > MOTION_HI for c, _ in steps):
        notes.append("Sprung zwischen Frames zu groß (wirkt wie ein anderes Bild)")
    same = [_same_character(used[0], f) for f in used[1:]]
    # Same character and smooth loop only count as far as something moves: a still image is no animation.
    parts["Gleiche Figur"] = 15.0 * max(0.0, (min(same) - 0.5) / 0.5) * motion
    if min(same) < 0.8:
        notes.append("Farben oder Größe der Figur ändern sich stark zwischen den Frames")
    loop = step(used[-1], used[0])
    parts["Schleife"] = 10.0 * motion * (0.5 if _is_still(*loop) else _motion_score(*loop))
    if loop[0] > MOTION_HI:
        notes.append("letzter Frame passt nicht zum ersten (Schleife ruckelt)")
    diffs = [{"change": round(c, 3), "move": list(o)} for c, o in steps + [loop]]
    if len(used) < frames_wanted:
        # Too few frames: motion, character and loop count only for the share of steps delivered
        # (2 of 4 frames = 1 of 3 steps), so a short flip-flop cannot pass as the full loop.
        share = (len(used) - 1) / (frames_wanted - 1)
        for k in ("Bewegung", "Gleiche Figur", "Schleife"):
            parts[k] *= share
    score = round(sum(parts.values()), 1)
    return {"score": score, "parts": {k: round(v, 1) for k, v in parts.items()}, "notes": notes,
            "diffs": diffs}


def _images(frames: list[list[str]], palette: dict[str, Any], width: int, height: int,
            scale: int) -> list[Image.Image]:
    return [Image.open(io.BytesIO(pixel.render(pixel.normalize(f, width, height), palette, scale)))
            .convert("RGBA") for f in frames]


def sprite_sheet(frames: list[list[str]], palette: dict[str, Any], width: int, height: int,
                 scale: int = 1, gap: int = 0) -> bytes:
    imgs = _images(frames, palette, width, height, scale)
    w = imgs[0].width
    sheet = Image.new("RGBA", (len(imgs) * w + gap * (len(imgs) - 1), imgs[0].height), (0, 0, 0, 0))
    for i, im in enumerate(imgs):
        sheet.paste(im, (i * (w + gap), 0))
    buf = io.BytesIO()
    sheet.save(buf, "PNG")
    return buf.getvalue()


def gif(frames: list[list[str]], palette: dict[str, Any], width: int, height: int,
        scale: int = 8, ms: int = 160) -> bytes:
    imgs = [_on_white(im) for im in _images(frames, palette, width, height, scale)]
    buf = io.BytesIO()
    imgs[0].save(buf, "GIF", save_all=True, append_images=imgs[1:], duration=ms, loop=0, disposal=2)
    return buf.getvalue()


def _on_white(im: Image.Image) -> Image.Image:
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB")
