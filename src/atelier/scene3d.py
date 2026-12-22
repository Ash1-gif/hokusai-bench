"""3D stage ("Bühne") for Suite E: simple shapes in a scene, rendered isometric, graded by rules.

Coordinates: x to the right, y to the back, z up, in metres. Ground is z = 0. Every shape is placed
by the centre of its bottom (x, y, z), so "standing on the ground" simply means z = 0.
Shapes: box (w × d × h), sphere (diameter w), cylinder (diameter w, height h), cone (base diameter w,
height h), pyramid (square base w × d, height h). Colours are names from COLORS.

The renderer uses Pillow only. The grader checks what the brief asks for (objects, colours,
relations like "stacked" or "on top of") plus physics: nothing floats, everything stays in the scene.
"""

from __future__ import annotations

import io
import math
from dataclasses import asdict, dataclass
from typing import Any

from PIL import Image, ImageDraw

COLORS = {
    "white": "#f4f4f4", "black": "#2b2b33", "gray": "#8b93a6", "red": "#d1495b", "orange": "#f08a24",
    "yellow": "#f6d743", "green": "#5fb35b", "darkgreen": "#2f7a4a", "blue": "#3b6fd1",
    "lightblue": "#7ec8f0", "brown": "#8a5a3b", "pink": "#f2a7c3", "purple": "#8e5bc9", "beige": "#e8d3a9",
}
KINDS = ("box", "sphere", "cylinder", "cone", "pyramid")
LIMIT_XY, LIMIT_Z = 10.0, 15.0
MAX_SHAPES = 60


class SceneError(ValueError):
    pass


@dataclass
class Shape:
    id: int
    kind: str
    x: float
    y: float
    z: float
    w: float
    d: float
    h: float
    color: str
    name: str = ""

    @property
    def top(self) -> float:
        return self.z + self.h

    def footprint(self) -> tuple[float, float, float, float]:
        return (self.x - self.w / 2, self.y - self.d / 2, self.x + self.w / 2, self.y + self.d / 2)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}


def _num(v: Any, name: str, lo: float, hi: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise SceneError(f"{name} muss eine Zahl sein") from None
    if not math.isfinite(f) or not lo <= f <= hi:
        raise SceneError(f"{name} muss zwischen {lo} und {hi} liegen")
    return f


class Scene:
    def __init__(self) -> None:
        self.shapes: list[Shape] = []
        self.next_id = 1
        self.listeners: list[Any] = []

    def _changed(self) -> None:
        for fn in self.listeners:
            fn(self)

    # -- tools ------------------------------------------------------------------------------
    def new_scene(self) -> dict[str, Any]:
        self.shapes.clear()
        self.next_id = 1
        self._changed()
        return {"ok": True, "shapes": 0}

    def _make(self, sid: int, kind: str, x: Any, y: Any, z: Any, w: Any, d: Any, h: Any, color: str,
              name: str) -> Shape:
        if kind not in KINDS:
            raise SceneError(f"kind muss eines von {', '.join(KINDS)} sein")
        if color not in COLORS:
            raise SceneError(f"Farbe '{color}' unbekannt. Erlaubt: {', '.join(COLORS)}")
        w = _num(w, "w", 0.05, 20)
        if kind == "sphere":
            d = h = w
        elif kind in ("cylinder", "cone"):
            d = w
            h = _num(h if h is not None else w, "h", 0.05, 20)
        else:
            d = _num(d if d is not None else w, "d", 0.05, 20)
            h = _num(h if h is not None else w, "h", 0.05, 20)
        return Shape(sid, kind, _num(x, "x", -LIMIT_XY, LIMIT_XY), _num(y, "y", -LIMIT_XY, LIMIT_XY),
                     _num(z, "z", 0, LIMIT_Z), w, d, h, color, str(name or "")[:40])

    def add_shape(self, kind: str, x: Any = 0, y: Any = 0, z: Any = 0, w: Any = 1, d: Any = None,
                  h: Any = None, color: str = "gray", name: str = "") -> dict[str, Any]:
        if len(self.shapes) >= MAX_SHAPES:
            raise SceneError(f"Höchstens {MAX_SHAPES} Formen")
        s = self._make(self.next_id, kind, x, y, z, w, d, h, color, name)
        self.shapes.append(s)
        self.next_id += 1
        self._changed()
        return {"ok": True, "id": s.id, "shape": s.to_dict(), "supported": self.supported(s)}

    def _get(self, sid: Any) -> Shape:
        for s in self.shapes:
            if s.id == int(sid):
                return s
        raise SceneError(f"Keine Form mit id {sid}")

    def update_shape(self, id: Any, **changes: Any) -> dict[str, Any]:
        s = self._get(id)
        cur = s.to_dict()
        cur.update({k: v for k, v in changes.items() if v is not None and k in cur and k != "id"})
        new = self._make(s.id, cur["kind"], cur["x"], cur["y"], cur["z"], cur["w"], cur["d"], cur["h"],
                         cur["color"], cur["name"])
        self.shapes[self.shapes.index(s)] = new
        self._changed()
        return {"ok": True, "shape": new.to_dict(), "supported": self.supported(new)}

    def remove_shape(self, id: Any) -> dict[str, Any]:
        self.shapes.remove(self._get(id))
        self._changed()
        return {"ok": True, "shapes": len(self.shapes)}

    def list_scene(self) -> dict[str, Any]:
        return {"shapes": [{**s.to_dict(), "supported": self.supported(s)} for s in self.shapes]}

    def state(self) -> list[dict[str, Any]]:
        return [s.to_dict() for s in self.shapes]

    @classmethod
    def from_state(cls, shapes: list[dict[str, Any]]) -> "Scene":
        sc = cls()
        for d in shapes or []:
            sc.shapes.append(sc._make(int(d["id"]), d["kind"], d["x"], d["y"], d["z"], d["w"], d.get("d"),
                                      d.get("h"), d["color"], d.get("name", "")))
            sc.next_id = max(sc.next_id, int(d["id"]) + 1)
        return sc

    # -- physics ----------------------------------------------------------------------------
    def supporter(self, s: Shape) -> Shape | None:
        """The shape this one rests on (top surface at its bottom, footprints overlapping), if any."""
        best = None
        for o in self.shapes:
            if o is s or o.top < s.z - 0.15 or o.z >= s.z:
                continue
            # Resting contact: the bottom sits on the top of `o`, slightly sunk in is fine (snowman balls).
            sink = o.top - s.z
            if not (-0.15 <= sink <= max(0.15, 0.45 * min(s.h, o.h))):
                continue
            ax0, ay0, ax1, ay1 = s.footprint()
            bx0, by0, bx1, by1 = o.footprint()
            ox = min(ax1, bx1) - max(ax0, bx0)
            oy = min(ay1, by1) - max(ay0, by0)
            if ox <= 0 or oy <= 0:
                continue
            # Centre of the upper shape must be over the lower one (else it would tip over).
            if not (bx0 - 0.05 <= s.x <= bx1 + 0.05 and by0 - 0.05 <= s.y <= by1 + 0.05):
                continue
            best = o
        return best

    def attached(self, s: Shape) -> bool:
        """Touches another shape (side contact): a nose on a head, a handle on a door."""
        for o in self.shapes:
            if o is s:
                continue
            ax0, ay0, ax1, ay1 = s.footprint()
            bx0, by0, bx1, by1 = o.footprint()
            gap = 0.08
            if (ax0 <= bx1 + gap and bx0 <= ax1 + gap and ay0 <= by1 + gap and by0 <= ay1 + gap
                    and s.z <= o.top + gap and o.z <= s.top + gap):
                return True
        return False

    def supported(self, s: Shape) -> str:
        if s.z <= 0.05:
            return "ground"
        if self.supporter(s):
            return "on_shape"
        if self.attached(s):
            return "attached"
        return "floating"


# -- rendering ----------------------------------------------------------------------------------
C30, S30 = math.cos(math.radians(30)), math.sin(math.radians(30))


def _shade(hex_color: str, f: float) -> tuple[int, int, int]:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(max(0, min(255, round(c * f))) for c in (r, g, b))  # type: ignore[return-value]


FRAME_MARGIN = 0.5


def _behind(a: Shape, b: Shape) -> bool | None:
    """Does a have to be drawn before b? None when they cannot cover each other in the picture."""
    ax0, ay0, ax1, ay1 = a.footprint()
    bx0, by0, bx1, by1 = b.footprint()
    # Picture coordinates: x - y across, (x + y) / 2 - z down.
    if ax1 - ay0 <= bx0 - by1 or bx1 - by0 <= ax0 - ay1:
        return None
    if (ax1 + ay1) * S30 - a.z <= (bx0 + by0) * S30 - b.top or (bx1 + by1) * S30 - b.z <= (ax0 + ay0) * S30 - a.top:
        return None
    # The axis on which they are furthest apart (or overlap least) decides: smaller x, smaller y and lower is behind.
    first = max(bx0 - ax1, by0 - ay1, b.z - a.top)
    second = max(ax0 - bx1, ay0 - by1, a.z - b.top)
    return first > second


def paint_order(shapes: list[Shape]) -> list[Shape]:
    """Back to front. Pairs decide, not the distance of the middles: a wide roof covers the columns under it."""
    left = sorted(shapes, key=lambda s: (round(s.x + s.y, 2), s.z))
    before = {id(b): {id(a) for a in left if a is not b and _behind(a, b)} for b in left}
    out: list[Shape] = []
    while left:
        # Shapes pushed into each other can form a circle, then the old order decides.
        s = next((s for s in left if not before[id(s)]), left[0])
        left.remove(s)
        out.append(s)
        for waiting in before.values():
            waiting.discard(id(s))
    return out


def render(scene: Scene, size: int = 512) -> bytes:
    """Isometric picture of the scene (front-right view, light from the top left)."""
    img = Image.new("RGB", (size, size), (238, 236, 230))
    draw = ImageDraw.Draw(img)

    def proj_raw(x: float, y: float, z: float) -> tuple[float, float]:
        return ((x - y) * C30, (x + y) * S30 - z)

    # Frame the shapes with a margin of ground, not the whole 8×8 stage: a small snowman fills the picture.
    pts = [] if scene.shapes else [proj_raw(x, y, 0) for x in (-4, 4) for y in (-4, 4)]
    for s in scene.shapes:
        x0, y0, x1, y1 = s.footprint()
        for x in (x0 - FRAME_MARGIN, x1 + FRAME_MARGIN):
            for y in (y0 - FRAME_MARGIN, y1 + FRAME_MARGIN):
                pts += [proj_raw(x, y, 0), proj_raw(x, y, s.top)]
    # Never zoom in further than a 2×2 patch of ground.
    pts += [proj_raw(x, y, 0) for x in (-1, 1) for y in (-1, 1)]
    minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
    miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
    scale = 0.84 * size / max(maxx - minx, maxy - miny, 1e-6)
    ox = size / 2 - (minx + maxx) / 2 * scale
    oy = size / 2 - (miny + maxy) / 2 * scale

    def P(x: float, y: float, z: float) -> tuple[float, float]:
        px, py = proj_raw(x, y, z)
        return (ox + px * scale, oy + py * scale)

    # ground grid
    for i in range(-4, 5):
        draw.line([P(i, -4, 0), P(i, 4, 0)], fill=(214, 211, 203))
        draw.line([P(-4, i, 0), P(4, i, 0)], fill=(214, 211, 203))

    def ellipse_pts(cx: float, cy: float, z: float, r: float, n: int = 36) -> list[tuple[float, float]]:
        return [P(cx + r * math.cos(t), cy + r * math.sin(t), z) for t in (2 * math.pi * i / n for i in range(n))]

    # shadows first
    for s in scene.shapes:
        if s.z <= 0.05:
            r = max(s.w, s.d) / 2 * 1.1
            draw.polygon(ellipse_pts(s.x + 0.15, s.y + 0.15, 0, r), fill=(220, 217, 209))

    for s in paint_order(scene.shapes):
        col = COLORS[s.color]
        top, left, right = _shade(col, 1.08), _shade(col, 0.9), _shade(col, 0.7)
        edge = _shade(col, 0.45)
        x0, y0, x1, y1 = s.footprint()
        if s.kind == "box":
            draw.polygon([P(x1, y0, s.z), P(x1, y1, s.z), P(x1, y1, s.top), P(x1, y0, s.top)], fill=left, outline=edge)
            draw.polygon([P(x0, y1, s.z), P(x1, y1, s.z), P(x1, y1, s.top), P(x0, y1, s.top)], fill=right, outline=edge)
            draw.polygon([P(x0, y0, s.top), P(x1, y0, s.top), P(x1, y1, s.top), P(x0, y1, s.top)], fill=top, outline=edge)
        elif s.kind == "pyramid":
            apex = P(s.x, s.y, s.top)
            for far in ((x1, y0), (x0, y1)):  # a flat roof shows its back too
                draw.polygon([P(x0, y0, s.z), P(*far, s.z), apex], fill=top, outline=edge)
            draw.polygon([P(x1, y0, s.z), P(x1, y1, s.z), apex], fill=left, outline=edge)
            draw.polygon([P(x0, y1, s.z), P(x1, y1, s.z), apex], fill=right, outline=edge)
        elif s.kind in ("cylinder", "cone"):
            r = s.w / 2
            base = ellipse_pts(s.x, s.y, s.z, r)
            n = len(base)
            lo = min(range(n), key=lambda i: base[i][0])
            hi = max(range(n), key=lambda i: base[i][0])
            front = [base[i] for i in range(n) if base[i][1] >= (base[lo][1] + base[hi][1]) / 2]
            if s.kind == "cylinder":
                topp = ellipse_pts(s.x, s.y, s.top, r)
                draw.polygon(base, fill=left)
                draw.polygon([base[lo], topp[lo], topp[hi], base[hi]], fill=left)
                draw.line([base[lo], topp[lo]], fill=edge)
                draw.line([base[hi], topp[hi]], fill=edge)
                draw.line(sorted(front), fill=edge)
                draw.polygon(topp, fill=top, outline=edge)
            else:
                apex = P(s.x, s.y, s.top)
                draw.polygon(base, fill=left)
                draw.polygon([base[lo], apex, base[hi]], fill=left)
                draw.line([base[lo], apex, base[hi]], fill=edge)
                draw.line(sorted(front), fill=edge)
        elif s.kind == "sphere":
            r = s.w / 2
            cx, cy = P(s.x, s.y, s.z + r)
            rr = r * scale
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=right, outline=edge)
            draw.ellipse([cx - rr * 0.92, cy - rr * 0.96, cx + rr * 0.78, cy + rr * 0.74], fill=left)
            draw.ellipse([cx - rr * 0.6, cy - rr * 0.7, cx + rr * 0.1, cy], fill=top)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


# -- grading ------------------------------------------------------------------------------------
def _matches(s: Shape, sel: dict[str, Any]) -> bool:
    kinds = sel.get("kind")
    colors = sel.get("color")
    if kinds and s.kind not in (kinds if isinstance(kinds, list) else [kinds]):
        return False
    if colors and s.color not in (colors if isinstance(colors, list) else [colors]):
        return False
    return True


def _stack(scene: Scene, sel: dict[str, Any], count: int, decreasing: bool) -> int:
    """Longest chain of matching shapes resting on each other (centres aligned)."""
    best = 0
    for s in scene.shapes:
        if not _matches(s, sel):
            continue
        chain, cur = 1, s
        while True:
            up = [o for o in scene.shapes if o is not cur and _matches(o, sel) and scene.supporter(o) is cur
                  and abs(o.x - cur.x) <= 0.35 * cur.w and abs(o.y - cur.y) <= 0.35 * cur.d
                  and (not decreasing or o.w < cur.w)]
            if not up:
                break
            cur = up[0]
            chain += 1
        best = max(best, chain)
    return min(best, count)


def _pick(scene: Scene, sel: dict[str, Any]) -> list[Shape]:
    return [s for s in scene.shapes if _matches(s, sel)]


def _touch(a: Shape, b: Shape) -> bool:
    return Scene.attached(_Pair(a, b), a)


def _stands_on(upper: Shape, lower: Shape) -> bool:
    return _Pair(upper, lower).supporter(upper) is lower


def _carried(scene: Scene, rel: dict[str, Any]) -> float:
    """One upper shape (a roof) lies on `count` lower ones (columns) that reach its underside on all sides of its middle."""
    best = 0.0
    for up in _pick(scene, rel["upper"]):
        x0, y0, x1, y1 = up.footprint()
        low = [o for o in _pick(scene, rel["lower"]) if o is not up and abs(o.top - up.z) <= 0.12
               and x0 - 0.05 <= o.x <= x1 + 0.05 and y0 - 0.05 <= o.y <= y1 + 0.05]
        if not low:
            continue
        around = min(o.x for o in low) < up.x < max(o.x for o in low) and min(o.y for o in low) < up.y < max(o.y for o in low)
        best = max(best, min(1.0, len(low) / int(rel["count"])) * (1.0 if around else 0.5))
    return best


def _each(scene: Scene, rel: dict[str, Any]) -> float:
    """Share of the wanted `count` shapes that have at least `min` partners: touching them, or standing on them / carrying them."""
    how = {"touch": _touch, "on": _stands_on, "carries": lambda a, b: _stands_on(b, a)}[rel.get("how", "touch")]
    partners = _pick(scene, rel["has"])
    good = sum(sum(how(s, o) for o in partners if o is not s) >= int(rel.get("min", 1)) for s in _pick(scene, rel["of"]))
    return min(1.0, good / int(rel["count"]))


def _even(values: list[float]) -> bool:
    gaps = [b - a for a, b in zip(values, values[1:])]
    return all(g > 0.2 for g in gaps) and max(gaps) - min(gaps) <= 0.15 * max(gaps) if gaps else True


def _grid(scene: Scene, rel: dict[str, Any]) -> float:
    """rows x cols equal shapes at equal distances. Half the points when all stand in rows but at uneven distances or in uneven sizes."""
    shapes, want = _pick(scene, rel["of"]), sorted((int(rel["rows"]), int(rel["cols"])))
    if len(shapes) != want[0] * want[1]:
        return 0.0

    def lines(values: list[float]) -> list[list[float]]:
        out: list[list[float]] = []
        for v in sorted(values):
            if out and v - out[-1][-1] <= 0.15:
                out[-1].append(v)
            else:
                out.append([v])
        return out

    xs, ys = lines([s.x for s in shapes]), lines([s.y for s in shapes])
    if sorted((len(xs), len(ys))) != want or any(len(v) != len(ys) for v in xs) or any(len(v) != len(xs) for v in ys):
        return 0.0
    even = all(_even([sum(v) / len(v) for v in axis]) for axis in (xs, ys))
    same = all(max(vals) - min(vals) <= 0.1 * max(vals) for vals in ([s.w for s in shapes], [s.h for s in shapes])) and \
        max(s.z for s in shapes) - min(s.z for s in shapes) <= 0.1
    return 1.0 if even and same else 0.5


def _apart(scene: Scene, rel: dict[str, Any]) -> float:
    """Shapes of one kind stand next to each other, none is pushed into another."""
    shapes = _pick(scene, rel["of"])
    if len(shapes) < int(rel["count"]):
        return 0.0

    def inside(a: Shape, b: Shape) -> bool:
        ax0, ay0, ax1, ay1 = a.footprint()
        bx0, by0, bx1, by1 = b.footprint()
        return min(min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0), min(a.top, b.top) - max(a.z, b.z)) > 0.1

    return float(not any(inside(a, b) for i, a in enumerate(shapes) for b in shapes[i + 1:]))


RELATIONS = {"carried": _carried, "each": _each, "grid": _grid, "apart": _apart}


def grade(scene: Scene, args: dict[str, Any]) -> dict[str, Any]:
    """Score 0–100: brief objects 40, relations 35, physics 25 (or args["weights"]). Notes say what is missing."""
    w_obj, w_rel, w_phys = (float(w) for w in args.get("weights", (40, 35, 25)))
    notes: list[str] = []
    shapes = scene.shapes
    if not shapes:
        return {"score": 0.0, "parts": {}, "notes": ["Szene ist leer"]}

    reqs = args.get("requirements", [])
    got = 0.0
    for r in reqs:
        n = sum(1 for s in shapes if _matches(s, r))
        need, cap = int(r.get("min", 1)), r.get("max")
        part = min(n, need) / need if need else 1.0
        if cap is not None and n > int(cap):
            part *= 0.5
            notes.append(f"{r['label']}: {n} statt höchstens {cap}")
        elif n < need:
            notes.append(f"{r['label']}: {n} von {need}")
        got += part
    req_score = w_obj * got / len(reqs) if reqs else w_obj

    rels = args.get("relations", [])
    rel_got = 0.0
    for rel in rels:
        t = rel["type"]
        if t == "stack":
            n = _stack(scene, rel.get("of", {}), int(rel["count"]), bool(rel.get("decreasing")))
            part = (n - 1) / (int(rel["count"]) - 1) if int(rel["count"]) > 1 else float(n >= 1)
        elif t == "on":
            part = float(any(_matches(s, rel["upper"]) and (sup := scene.supporter(s)) is not None
                             and _matches(sup, rel["lower"]) for s in shapes))
        elif t == "attached":
            part = float(any(_matches(s, rel["part"]) and any(
                _matches(o, rel["to"]) and Scene.attached(_Pair(s, o), s) for o in shapes if o is not s)
                for s in shapes))
        elif t == "near":
            part = float(any(_matches(a, rel["a"]) and _matches(b, rel["b"]) and a is not b
                             and math.hypot(a.x - b.x, a.y - b.y) <= float(rel["max_dist"])
                             for a in shapes for b in shapes))
        elif t in RELATIONS:
            part = RELATIONS[t](scene, rel)
        else:
            raise ValueError(f"Unbekannte Relation {t}")
        rel_got += max(0.0, min(1.0, part))
        if part < 1:
            notes.append(f"{rel['label']} fehlt" if part == 0 else f"{rel['label']} nur teilweise")
    rel_score = w_rel * rel_got / len(rels) if rels else w_rel

    floating = [s for s in shapes if scene.supported(s) == "floating"]
    phys = w_phys * (1 - len(floating) / len(shapes))
    if floating:
        notes.append(f"{len(floating)} Form(en) schweben: " + ", ".join(f"#{s.id} {s.kind}" for s in floating[:5]))
    lo, hi = int(args.get("min_shapes", 1)), int(args.get("max_shapes", MAX_SHAPES))
    if len(shapes) < lo:
        phys *= len(shapes) / lo
        notes.append(f"nur {len(shapes)} Formen, mindestens {lo} erwartet")
    elif len(shapes) > hi:
        phys *= 0.7
        notes.append(f"{len(shapes)} Formen, höchstens {hi} sinnvoll")
    parts = {"Objekte": round(req_score, 1), "Beziehungen": round(rel_score, 1), "Physik": round(phys, 1)}
    return {"score": round(req_score + rel_score + phys, 1), "parts": parts, "notes": notes}


class _Pair(Scene):
    """Scene with two shapes, to ask "do these two touch?"."""

    def __init__(self, a: Shape, b: Shape) -> None:
        super().__init__()
        self.shapes = [a, b]
