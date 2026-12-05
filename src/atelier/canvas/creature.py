"""Creature kit: build a front-view monster sprite from named parts.

Local models are good at filling a structured description and bad at placing hundreds of pixels.
So the model only chooses parts ("body: pear, ears: pointy, tail: flame, …") and colors; this module
places them on the canvas, in a fixed depth order, with shading, inner outlines and an outer outline.

Coordinates are pixel indices; the creature is mirrored around the vertical middle (x = (w-1)/2), so
every symmetric part is computed for the left side and mirrored. Tails sit on the right side.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

OUTLINE = "K"
SHADE = {"O": "R", "Y": "O", "G": "H", "B": "D", "L": "B", "C": "L", "S": "R", "W": "A", "R": "P",
         "A": "D", "N": "P", "P": "D", "H": "D", "D": "P"}
LIGHT = {"B": "L", "L": "C", "D": "B", "O": "Y", "R": "O", "H": "G", "P": "S", "N": "O", "A": "W"}

COLORS = ["B", "L", "C", "D", "O", "Y", "R", "G", "H", "N", "P", "A", "S", "W"]

# Allowed values, also used for the tool's JSON schema (llama.cpp turns enums into a grammar).
OPTIONS: dict[str, dict[str, list[str]]] = {
    "body": {"shape": ["round", "oval", "pear", "wide", "dome", "ghost"], "size": ["s", "m", "l"]},
    "head": {"size": ["none", "s", "m", "l"]},
    "ears": {"style": ["none", "pointy", "round", "long", "fins"]},
    "eyes": {"style": ["shiny", "big", "cute", "angry", "sleepy", "owl"]},
    "mouth": {"style": ["smile", "open", "fangs", "beak", "none"]},
    "snout": {"style": ["none", "small", "long", "beak", "needle", "nose", "pointed"]},
    "belly": {"style": ["none", "oval"]},
    "arms": {"style": ["none", "paws", "flippers", "wings", "leaves", "big_wings", "folded_wings",
                       "long_arms", "claws"]},
    "feet": {"style": ["none", "paws", "stubby"]},
    "tail": {"style": ["none", "flame", "fluffy", "bolt", "leaf", "fish", "feather", "long"]},
    "crest": {"style": ["none", "spikes", "leaves", "flame", "bolt", "horns", "leaves_back", "spikes_back",
                        "feathers", "antennae", "crystals_back", "antlers"]},
    "pattern": {"style": ["none", "cheeks", "spots", "stripes", "bolt", "mask", "facial_disc", "chevrons", "bands", "whiskers"]},
    "extra": {"style": ["none", "bubble", "flower", "tentacles", "bolt_tentacles", "sparks", "shell", "halo", "branch", "mound"]},
}

DEFAULTS: dict[str, dict[str, str]] = {
    "body": {"shape": "round", "size": "m", "color": "B"},
    "head": {"size": "none", "color": ""},
    "ears": {"style": "none", "color": "", "inner": ""},
    "eyes": {"style": "shiny"},
    "mouth": {"style": "smile"},
    "snout": {"style": "none", "color": "W"},
    "belly": {"style": "none", "color": "W"},
    "arms": {"style": "none", "color": ""},
    "feet": {"style": "none", "color": ""},
    "tail": {"style": "none", "color": "", "tip": ""},
    "crest": {"style": "none", "color": ""},
    "pattern": {"style": "none", "color": "R"},
    "extra": {"style": "none", "color": "C"},
}

# Parts that get their own outline where they lie in front of another part.
SOLID = {"tail", "crest_back", "ears", "feet", "body", "arms", "head", "crest", "extra", "snout"}


def json_schema() -> dict[str, Any]:
    """Schema for the build_creature tool: every part optional, values from fixed lists."""
    props: dict[str, Any] = {}
    for part, opts in OPTIONS.items():
        p: dict[str, Any] = {k: {"type": "string", "enum": v} for k, v in opts.items()}
        for key in DEFAULTS[part]:
            if key not in p:
                p[key] = {"type": "string", "enum": COLORS}
        props[part] = {"type": "object", "properties": p}
    return {"type": "object", "properties": props, "required": ["body", "eyes"]}


class SpecError(ValueError):
    pass


def normalize_spec(spec: dict[str, Any]) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Fill defaults, check values; unknown values become defaults with a note (no hard failure)."""
    notes: list[str] = []
    if not isinstance(spec, dict):
        raise SpecError("Beschreibung muss ein Objekt sein, z. B. {\"body\": {...}, \"eyes\": {...}}")
    out: dict[str, dict[str, str]] = {}
    for part, defaults in DEFAULTS.items():
        given = spec.get(part) or {}
        if isinstance(given, str):  # "ears": "pointy"
            given = {"style": given} if "style" in defaults else {"shape": given}
        if not isinstance(given, dict):
            given = {}
        cur = dict(defaults)
        for key, val in given.items():
            if key not in defaults or val is None:  # MCP tool sends unset fields as None: keep the default
                continue
            val = str(val).strip()
            allowed = OPTIONS.get(part, {}).get(key, COLORS)
            if key in ("color", "inner", "tip"):
                val = val[:1].upper()
            if val and val not in allowed:
                notes.append(f"{part}.{key}='{val}' unbekannt, nehme '{defaults[key] or 'Körperfarbe'}'")
                continue
            cur[key] = val
        out[part] = cur
    for part in spec:
        if part not in DEFAULTS:
            notes.append(f"Teil '{part}' gibt es nicht (erlaubt: {', '.join(DEFAULTS)})")
    body_color = out["body"]["color"] or "B"
    for part in ("head", "ears", "arms", "feet", "tail", "crest"):
        if not out[part].get("color"):
            out[part]["color"] = body_color
    snout_given = spec.get("snout") if isinstance(spec.get("snout"), dict) else {}
    if out["snout"]["style"] in ("beak", "needle") and not snout_given.get("color"):
        out["snout"]["color"] = "O"
    extra_given = spec.get("extra") if isinstance(spec.get("extra"), dict) else {}
    if out["extra"]["style"] in ("branch", "mound") and not extra_given.get("color"):
        out["extra"]["color"] = "N"
    if out["snout"]["style"] == "nose" and not snout_given.get("color"):
        out["snout"]["color"] = "S"
    # A beak must stand out from the face, else it vanishes (white beak on a white owl).
    face = out["head"]["color"] if out["head"]["size"] != "none" else out["body"]["color"]
    light = {"W", "L", "C", "A", "S"}
    if out["snout"]["style"] in ("beak", "needle", "nose") and (
            out["snout"]["color"] == face or (out["snout"]["color"] in light and face in light)):
        new = "O" if face not in ("O", "Y", "R") else "N"
        notes.append(f"snout.color={out['snout']['color']} hebt sich nicht vom Gesicht ab, nehme {new}")
        out["snout"]["color"] = new
    # Owl eyes need room: a small body without a head becomes medium.
    if out["eyes"]["style"] == "owl" and out["head"]["size"] == "none" and out["body"]["size"] == "s":
        out["body"]["size"] = "m"
        notes.append("eyes=owl braucht Platz: body.size s → m")
    if not out["tail"]["tip"]:
        out["tail"]["tip"] = {"flame": "Y", "fluffy": "W", "bolt": "Y"}.get(out["tail"]["style"], out["tail"]["color"])
    return out, notes


@dataclass
class Frame:
    """Where the face and body ended up, so later parts can attach."""
    cx: float
    bcy: float
    brx: float
    bry: float
    btop: float
    bbottom: float
    fcy: float
    fr: float
    ftop: float


class Painter:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.px: dict[tuple[int, int], str] = {}
        self.owner: dict[tuple[int, int], int] = {}
        self.solid: dict[int, bool] = {}
        self.z = 0

    def layer(self, solid: bool) -> int:
        self.z += 1
        self.solid[self.z] = solid
        return self.z

    def put(self, x: int, y: int, c: str, z: int, mirror: bool = False) -> None:
        for xx in ((x, self.w - 1 - x) if mirror else (x,)):
            if 0 <= xx < self.w and 0 <= y < self.h:
                self.px[(xx, y)] = c
                self.owner[(xx, y)] = z

    def mask_ellipse(self, cx: float, cy: float, rx: float, ry: float, angle: float = 0.0,
                     taper: float = 0.0) -> list[tuple[int, int]]:
        """Pixels inside an ellipse; taper > 0 narrows the top (pear)."""
        out = []
        ca, sa = math.cos(angle), math.sin(angle)
        for y in range(int(cy - max(rx, ry)) - 1, int(cy + max(rx, ry)) + 2):
            for x in range(int(cx - max(rx, ry)) - 1, int(cx + max(rx, ry)) + 2):
                dx, dy = x - cx, y - cy
                u, v = dx * ca + dy * sa, -dx * sa + dy * ca
                rxx = rx
                if taper:
                    t = min(1.0, max(0.0, (v / ry + 1) / 2))
                    rxx = rx * (1 - taper + taper * t)
                if (u / rxx) ** 2 + (v / ry) ** 2 <= 1.0:
                    out.append((x, y))
        return out

    def mask_poly(self, pts: list[tuple[float, float]]) -> list[tuple[int, int]]:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        out = []
        for y in range(int(min(ys)) - 1, int(max(ys)) + 2):
            for x in range(int(min(xs)) - 1, int(max(xs)) + 2):
                inside = False
                j = len(pts) - 1
                for i in range(len(pts)):
                    xi, yi = pts[i]
                    xj, yj = pts[j]
                    if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi:
                        inside = not inside
                    j = i
                if inside:
                    out.append((x, y))
        return out

    def mask_stroke(self, pts: list[tuple[float, float]], r0: float, r1: float) -> list[tuple[int, int]]:
        out: set[tuple[int, int]] = set()
        steps = 24
        for k in range(steps + 1):
            t = k / steps
            seg = t * (len(pts) - 1)
            i = min(int(seg), len(pts) - 2)
            f = seg - i
            x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f
            y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f
            r = r0 + (r1 - r0) * t
            out.update(self.mask_ellipse(x, y, r, r))
        return sorted(out)

    def fill(self, mask: list[tuple[int, int]], color: str, z: int, shade: bool = True,
             mirror: bool = False, cy: float | None = None, ry: float | None = None) -> None:
        """Fill with light from the top left, like handheld battle sprites.
        shade=True: a two-pixel shadow crescent along the lower right edge and a small highlight spot
        up left; False: only a one-pixel shadow rim on large parts. Shadows follow the part's own edge,
        so they never cut across a face."""
        if not mask:
            return
        copies = [mask]
        if mirror:
            copies.append([(self.w - 1 - x, y) for x, y in mask])
        for pts in copies:
            inside = set(pts)
            ys = [q[1] for q in pts]
            xs = [q[0] for q in pts]
            cyy = cy if cy is not None else (min(ys) + max(ys)) / 2
            ryy = ry if ry is not None else max(1.0, (max(ys) - min(ys) + 1) / 2)
            cxx = (min(xs) + max(xs)) / 2
            half = max(1.0, (max(xs) - min(xs) + 1) / 2)
            big = len(pts) >= 12
            hx, hy = cxx - 0.38 * half, cyy - 0.5 * ryy
            hrx, hry = max(1.0, 0.26 * half), max(0.8, 0.2 * ryy)
            for x, y in pts:
                c = color
                if shade:
                    rim = any((x + dx, y + dy) not in inside for dx, dy in ((1, 1), (1, 2), (2, 1), (0, 2)))
                    if rim and color in SHADE and (x - cxx) / half + (y - cyy) / ryy > -0.2:
                        c = SHADE[color]
                    elif ryy >= 4 and color in LIGHT and ((x - hx) / hrx) ** 2 + ((y - hy) / hry) ** 2 <= 1:
                        c = LIGHT[color]
                elif big and color in SHADE and (x + 1, y + 1) not in inside and (x - cxx) / half + (y - cyy) / ryy > 0.3:
                    c = SHADE[color]
                self.put(x, y, c, z)

    def finish(self) -> list[str]:
        # Inner outline: a solid part's edge pixel next to a solid part behind it becomes dark.
        dark: list[tuple[int, int]] = []
        for (x, y), z in self.owner.items():
            if not self.solid.get(z):
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                oz = self.owner.get((x + dx, y + dy))
                if oz is not None and oz < z and self.solid.get(oz) and \
                        self.px[(x + dx, y + dy)] != self.px[(x, y)]:
                    dark.append((x, y))
                    break
        for p in dark:
            self.px[p] = OUTLINE
        # Outer outline around everything.
        ring = set()
        for (x, y) in list(self.px):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (x + dx, y + dy)
                if q not in self.px and 0 <= q[0] < self.w and 0 <= q[1] < self.h:
                    ring.add(q)
        for q in ring:
            self.px[q] = OUTLINE
        return ["".join(self.px.get((x, y), ".") for x in range(self.w)) for y in range(self.h)]


def render(spec: dict[str, Any], w: int = 32, h: int = 32) -> tuple[list[str], list[str]]:
    """Spec -> (grid rows, notes)."""
    s, notes = normalize_spec(spec)
    k = min(w, h) / 32.0
    p = Painter(w, h)
    cx = (w - 1) / 2

    # Geometry first (positions), drawing afterwards in depth order.
    body, head = s["body"], s["head"]
    brx, bry = {"s": (6.5, 6.0), "m": (8.5, 7.5), "l": (10.5, 9.0)}[body["size"]]
    shape = body["shape"]
    if shape == "oval":
        brx, bry = brx * 0.85, bry * 1.12
    elif shape == "wide":
        brx, bry = brx * 1.15, bry * 0.85
    has_head = head["size"] != "none"
    if has_head:
        brx, bry = brx * 0.8, bry * 0.78
    brx, bry = brx * k, bry * k
    bottom = (27.0 if s["feet"]["style"] == "none" else 26.0) * k
    if s["extra"]["style"] in ("tentacles", "bolt_tentacles"):
        bottom = 21.0 * k
    bcy = bottom - bry
    if shape == "dome":
        bcy = bottom - bry * 0.4
    btop = bcy - bry
    if has_head:
        hr = {"s": 5.0, "m": 6.5, "l": 8.0}[head["size"]] * k
        fcy = btop + 2.5 * k - hr * 0.85
        fcy = max(fcy, hr + 3 * k)
        fr = hr
        ftop = fcy - hr
    else:
        fr = min(brx, bry) * 0.9
        fcy = bcy - bry * 0.28
        ftop = btop
    f = Frame(cx, bcy, brx, bry, btop, bottom, fcy, fr, ftop)

    # --- behind the body ---
    tail = s["tail"]
    if tail["style"] != "none":
        z = p.layer(True)
        bx, by = cx + brx * 0.55, bcy + bry * 0.35
        if tail["style"] in ("flame", "fluffy"):
            right = min(cx + brx + 5.5 * k, w - 4.5 * k)
            path = [(bx, by), (right - 1.0 * k, bcy + bry * 0.45), (right, bcy - bry * 0.35)]
            r0, r1 = (2.4 * k, 2.0 * k) if tail["style"] == "flame" else (3.0 * k, 2.6 * k)
            p.fill(p.mask_stroke(path, r0, r1), tail["color"], z, shade=False)
            tx, ty = path[-1]
            if tail["style"] == "flame":
                # Teardrop flame: round base on the tail end, a tall middle tongue and a smaller side tongue.
                fl: set[tuple[int, int]] = set(p.mask_ellipse(tx, ty, 2.8 * k, 2.6 * k))
                fl.update(p.mask_poly([(tx - 2.6 * k, ty), (tx + 0.6 * k, ty - 7.0 * k), (tx + 2.6 * k, ty)]))
                fl.update(p.mask_poly([(tx - 2.8 * k, ty + 0.5 * k), (tx - 3.4 * k, ty - 4.2 * k), (tx - 0.5 * k, ty - 1.5 * k)]))
                fl = {q for q in fl if q[1] >= 1 and q[0] <= w - 2}
                p.fill(sorted(fl), tail["tip"], z, shade=False)
                inner = "Y" if tail["tip"] in ("O", "R") else ("W" if tail["tip"] == "Y" else "Y")
                core = p.mask_poly([(tx - 1.3 * k, ty + 1.0 * k), (tx + 0.3 * k, ty - 3.6 * k), (tx + 1.4 * k, ty + 1.0 * k)])
                p.fill(core, inner, z, shade=False)
            else:
                p.fill(p.mask_ellipse(tx, ty - 0.5 * k, 2.6 * k, 2.2 * k), tail["tip"], z, shade=False)
        elif tail["style"] == "bolt":
            pts = [(bx, by), (cx + brx + 3 * k, bcy + 0.5 * k), (cx + brx + 0.5 * k, bcy - 2 * k),
                   (cx + brx + 4 * k, bcy - bry - 1 * k)]
            m: set[tuple[int, int]] = set()
            for a, b in zip(pts, pts[1:]):
                m.update(p.mask_stroke([a, b], 1.2 * k, 1.2 * k))
            p.fill(sorted(m), tail["tip"] or "Y", z, shade=False)
        elif tail["style"] == "leaf":
            m = p.mask_ellipse(cx + brx + 2 * k, bcy - bry * 0.3, 2.2 * k, 5 * k, angle=-0.6)
            p.fill(m, tail["color"], z, shade=False)
        elif tail["style"] == "feather":
            # A fan of three long feathers behind the lower right body.
            for ang, ln in ((-0.25, 6.5), (0.25, 7.5), (0.75, 6.0)):
                ex_ = bx + math.cos(ang) * ln * k
                ey_ = by - math.sin(ang) * ln * k * 0.8
                fm = p.mask_ellipse((bx + ex_) / 2, (by + ey_) / 2, ln * k / 2, 1.5 * k, angle=-ang)
                p.fill([q for q in fm if q[0] <= w - 2], tail["color"], z, shade=False)
                p.fill(p.mask_ellipse(ex_ - math.cos(ang) * 1.2 * k, ey_ + math.sin(ang) * k, 1.0 * k, 1.0 * k),
                       tail["tip"], z, shade=False)
        elif tail["style"] == "long":
            right = min(cx + brx + 6 * k, w - 3 * k)
            path = [(bx, by), (cx + brx + 3 * k, bcy + bry * 0.7), (right, bcy - bry * 0.1), (right - 1.5 * k, bcy - bry * 0.6)]
            p.fill(p.mask_stroke(path, 1.5 * k, 0.7 * k), tail["color"], z, shade=False)
        elif tail["style"] == "fish":
            m = p.mask_poly([(bx, by), (cx + brx + 5 * k, bcy - bry * 0.4), (cx + brx + 4 * k, bcy + bry * 0.8)])
            p.fill(m, tail["color"], z, shade=False)

    arms = s["arms"]
    if arms["style"] == "big_wings":
        # Large feathered wings behind the body, three feather tips along the lower edge.
        z = p.layer(True)
        sx, sy = cx - brx * 0.55, bcy - bry * 0.45
        outer = max(1.0, cx - brx - 6 * k)
        wing = p.mask_poly([(sx, sy - 0.5 * k), (outer + 2 * k, max(1.0, sy - 4.5 * k)), (outer, sy),
                            (outer + 1.5 * k, sy + 3.5 * k), (sx, bcy + bry * 0.1)])
        p.fill([q for q in wing if q[0] <= cx], arms["color"], z, shade=False, mirror=True)
        tip = LIGHT.get(arms["color"], arms["color"])
        for i in range(3):  # feather tips along the lower edge, lighter than the wing
            fx = outer + 1.2 * k + i * 1.9 * k
            fy = sy + 3.3 * k - i * 0.9 * k
            p.fill(p.mask_ellipse(fx, fy, 0.9 * k, 1.4 * k), tip, z, shade=False, mirror=True)

    ex_s = s["extra"]
    branch_y = None
    if ex_s["style"] == "branch":
        # A branch across the top with two leaves; long arms reach up and hold it (sloth).
        z = p.layer(True)
        branch_y = max(2.5 * k, f.ftop - 2.5 * k)
        p.fill(p.mask_stroke([(1.5 * k, branch_y + 0.8 * k), (cx, branch_y), (w - 1 - 1.5 * k, branch_y - 0.6 * k)],
                             1.3 * k, 1.1 * k), ex_s["color"], z, shade=False)
        for lx_, ly_, ang in ((3.5 * k, branch_y + 2.6 * k, 0.6), (w - 1 - 5 * k, branch_y + 2.2 * k, -0.5)):
            p.fill(p.mask_ellipse(lx_, ly_, 1.3 * k, 2.6 * k, angle=ang), "G", z, shade=False)
    if ex_s["style"] == "shell":
        # Spiral shell on the back (upper right), like a snail.
        z = p.layer(True)
        r = max(4.5 * k, bry * 1.05)
        scx, scy = min(cx + brx * 0.35, w - r - 2), max(r + 1, bcy - bry * 0.95)
        p.fill(p.mask_ellipse(scx, scy, r, r), ex_s["color"], z, shade=True, cy=scy, ry=r)
        spiral = [(scx + math.cos(t) * r * (0.85 - t / 14), scy + math.sin(t) * r * (0.85 - t / 14))
                  for t in [i * 0.5 for i in range(0, 11)]]
        mm: set[tuple[int, int]] = set()
        for a1, b1 in zip(spiral, spiral[1:]):
            mm.update(p.mask_stroke([a1, b1], 0.45 * k, 0.45 * k))
        p.fill(sorted(mm), SHADE.get(ex_s["color"], OUTLINE), z, shade=False)

    crest = s["crest"]
    if crest["style"] == "crystals_back":
        z = p.layer(True)
        for i, ang in enumerate((205, 235, 262)):
            a = math.radians(ang)
            ex, ey = cx + math.cos(a) * brx, bcy + math.sin(a) * bry
            nx, ny = math.cos(a), math.sin(a)
            tip = (ex + nx * (5.5 - i * 0.5) * k, ey + ny * (5.5 - i * 0.5) * k)
            tx, ty = -ny, nx
            m = p.mask_poly([(ex + tx * 1.8 * k, ey + ty * 1.8 * k), tip, (ex - tx * 1.8 * k, ey - ty * 1.8 * k)])
            m = [q for q in m if q[0] <= cx]
            p.fill(m, crest["color"], z, shade=False, mirror=True)
            facet = [q for q in m if (q[0] - ex) * tx + (q[1] - ey) * ty > 0]
            p.fill(facet, LIGHT.get(crest["color"], "W"), z, shade=False, mirror=True)
    if crest["style"] in ("leaves_back", "spikes_back"):
        z = p.layer(True)
        for i, ang in enumerate((200, 225, 250, 272)):
            a = math.radians(ang)
            ex, ey = cx + math.cos(a) * brx, bcy + math.sin(a) * bry
            nx, ny = math.cos(a), math.sin(a)
            if crest["style"] == "leaves_back":
                m = p.mask_ellipse(ex + nx * 2.2 * k, ey + ny * 2.2 * k, 1.7 * k, 3.6 * k,
                                   angle=a - math.pi / 2)
            else:
                tip = (ex + nx * 5 * k, ey + ny * 5 * k)
                tx, ty = -ny, nx
                m = p.mask_poly([(ex + tx * 2.2 * k, ey + ty * 2.2 * k), tip, (ex - tx * 2.2 * k, ey - ty * 2.2 * k)])
            c = crest["color"] if i % 2 == 0 else SHADE.get(crest["color"], crest["color"])
            p.fill([q for q in m if q[0] <= cx], c, z, shade=False, mirror=True)

    ears = s["ears"]
    if ears["style"] != "none":
        z = p.layer(True)
        if ears["style"] == "pointy":
            base = [(cx - fr * 0.95, fcy - fr * 0.35), (cx - fr * 0.2, fcy - fr * 0.9)]
            apex = (cx - fr * 0.92, max(1.2 * k, fcy - fr * 1.65))
            p.fill(p.mask_poly([base[0], apex, base[1]]), ears["color"], z, shade=False, mirror=True)
            if not ears["inner"]:
                ears["inner"] = LIGHT.get(ears["color"], "S")
            if ears["inner"]:
                gx = (base[0][0] + apex[0] + base[1][0]) / 3
                gy = (base[0][1] + apex[1] + base[1][1]) / 3
                inner = [(gx + (x - gx) * 0.45, gy + (y - gy) * 0.45 + 0.6 * k) for x, y in (base[0], apex, base[1])]
                p.fill(p.mask_poly(inner), ears["inner"], z, shade=False, mirror=True)
        elif ears["style"] == "round":
            m = p.mask_ellipse(cx - fr * 0.68, fcy - fr * 0.82, fr * 0.36, fr * 0.36)
            p.fill(m, ears["color"], z, shade=False, mirror=True)
            if ears["inner"]:
                p.fill(p.mask_ellipse(cx - fr * 0.68, fcy - fr * 0.82, fr * 0.17, fr * 0.17), ears["inner"], z,
                       shade=False, mirror=True)
        elif ears["style"] == "long":
            m = p.mask_ellipse(cx - fr * 0.45, fcy - fr * 1.45, fr * 0.24, fr * 0.8, angle=-0.25)
            p.fill(m, ears["color"], z, shade=False, mirror=True)
            if ears["inner"]:
                p.fill(p.mask_ellipse(cx - fr * 0.45, fcy - fr * 1.4, fr * 0.1, fr * 0.55, angle=-0.25),
                       ears["inner"], z, shade=False, mirror=True)
        elif ears["style"] == "fins":
            m = p.mask_poly([(cx - fr * 0.8, fcy - fr * 0.45), (cx - fr * 1.5, fcy - fr * 0.6),
                             (cx - fr * 0.85, fcy + fr * 0.3)])
            p.fill(m, ears["color"], z, shade=False, mirror=True)

    feet = s["feet"]
    if feet["style"] != "none":
        z = p.layer(True)
        if feet["style"] == "paws":
            m = p.mask_ellipse(cx - brx * 0.5, bottom + 0.6 * k, 2.6 * k, 1.8 * k)
        else:
            m = p.mask_ellipse(cx - brx * 0.45, bottom + 0.4 * k, 1.8 * k, 1.6 * k)
        p.fill(m, feet["color"], z, shade=False, mirror=True)

    # --- body ---
    z = p.layer(True)
    if shape == "ghost":
        # Round top, the lower half narrows into a wisp that curls to the right.
        top_half = [q for q in p.mask_ellipse(cx, bcy, brx, bry) if q[1] <= bcy]
        wisp = p.mask_poly([(cx - brx, bcy), (cx - brx * 0.75, bcy + bry * 0.6), (cx - brx * 0.2, bcy + bry * 0.85),
                            (cx + brx * 0.4, bcy + bry * 0.75), (cx + brx * 1.15, bottom + 0.5 * k),
                            (cx + brx * 0.95, bcy + bry * 0.2), (cx + brx, bcy)])
        m = sorted(set(top_half) | set(wisp))
    elif shape == "dome":
        m = [q for q in p.mask_ellipse(cx, bcy, brx, bry) if q[1] <= bcy + bry * 0.4]
        bot = max(q[1] for q in m)
        m = [q for q in m if not (q[1] == bot and int(q[0] - cx + 0.5) % 3 == 0)]  # scalloped hem
    else:
        m = p.mask_ellipse(cx, bcy, brx, bry, taper=0.35 if shape == "pear" else 0.0)
    p.fill(m, body["color"], z, cy=bcy, ry=bry)

    if ex_s["style"] == "mound":
        # The creature looks out of a dirt mound that hides its lower body (mole); arms rest on it.
        z = p.layer(True)
        mtop = bcy + bry * 0.35
        mound = [q for q in p.mask_ellipse(cx, bottom + 2 * k, min(cx - 1, brx + 4 * k), bottom + 2 * k - mtop)
                 if q[1] <= min(h - 2, bottom + 1 * k)]
        p.fill(mound, ex_s["color"], z, shade=False)
        dark = SHADE.get(ex_s["color"], OUTLINE)
        for dx, dy in ((-0.55, 0.45), (-0.2, 0.75), (0.15, 0.4), (0.5, 0.7)):
            p.fill(p.mask_ellipse(cx + dx * (brx + 3 * k), mtop + dy * (bottom - mtop), 0.9 * k, 0.6 * k), dark, z,
                   shade=False)

    if arms["style"] == "folded_wings":
        # Wings lying along the body sides, from the shoulder down, with darker feather tips.
        z = p.layer(True)
        wx, wy = cx - brx * 0.72, bcy + bry * 0.1
        m = p.mask_ellipse(wx, wy, max(1.8 * k, brx * 0.32), bry * 0.78, angle=0.25)
        m = [q for q in m if q[0] <= cx - 1]
        p.fill(m, arms["color"], z, shade=False, mirror=True)
        if m:
            bot = max(q[1] for q in m)
            tips = [q for q in m if q[1] >= bot - 1 * k]
            p.fill(tips, SHADE.get(arms["color"], OUTLINE), z, shade=False, mirror=True)
    elif arms["style"] not in ("none", "big_wings"):
        z = p.layer(True)
        ax, ay = cx - brx * 0.92, bcy + bry * 0.05
        if arms["style"] == "paws":
            m = p.mask_ellipse(ax, ay + 1 * k, 1.9 * k, 2.2 * k)
        elif arms["style"] == "flippers":
            m = p.mask_ellipse(ax - 1.5 * k, ay + 2 * k, 1.6 * k, 3.6 * k, angle=0.7)
        elif arms["style"] == "wings":
            m = p.mask_poly([(ax + 1 * k, ay - 2 * k), (ax - 5 * k, ay - 5 * k), (ax - 3 * k, ay + 1 * k),
                             (ax + 1 * k, ay + 2 * k)])
        elif arms["style"] == "long_arms":
            # Long hanging arms down past the belly (sloth, ape), with a hooked hand.
            if branch_y is not None:  # reaching up to the branch, hands over it
                m = p.mask_stroke([(ax + 1.0 * k, ay - 1 * k), (ax - 1.6 * k, (ay + branch_y) / 2),
                                   (ax - 0.8 * k, branch_y - 0.5 * k)], 1.5 * k, 1.3 * k)
                m = [q for q in m if q[1] >= 1]
            else:
                m = p.mask_stroke([(ax + 0.5 * k, ay - 1 * k), (ax - 1.8 * k, ay + 4 * k), (ax - 1.5 * k, ay + 8 * k)],
                                  1.4 * k, 1.1 * k)
                m = [q for q in m if q[1] < h - 1]
        elif arms["style"] == "claws":
            # Big flat digging paws with three light claws (mole).
            m = p.mask_ellipse(ax - 0.8 * k, ay + 1.5 * k, 2.8 * k, 2.2 * k)
        else:  # leaves
            m = p.mask_ellipse(ax - 2 * k, ay + 1 * k, 1.6 * k, 3.4 * k, angle=0.9)
        p.fill(m, arms["color"], z, shade=False, mirror=True)
        if arms["style"] in ("claws", "long_arms") and m and not (branch_y is not None and arms["style"] == "long_arms"):
            bot = max(q[1] for q in m)
            left = min(q[0] for q in m if q[1] >= bot - 1)
            for i in range(3):
                p.put(left + i * 2 if arms["style"] == "claws" else left + i, bot + 1,
                      "W" if arms["style"] == "claws" else OUTLINE, z, mirror=True)

    if s["belly"]["style"] != "none":
        z = p.layer(False)
        m = p.mask_ellipse(cx, bcy + bry * 0.28, brx * 0.55, bry * 0.55)
        p.fill(m, s["belly"]["color"], z, shade=False)

    pat = s["pattern"]
    if pat["style"] != "none":
        z = p.layer(False)
        body_px = {q for q, zz in p.owner.items() if p.px[q] != OUTLINE}
        if pat["style"] == "cheeks":
            pass  # drawn with the face, on top of the head
        elif pat["style"] == "spots":
            m = p.mask_ellipse(cx - brx * 0.55, bcy + bry * 0.1, 1.3 * k, 1.3 * k)
            p.fill([q for q in m if q in body_px], pat["color"], z, shade=False, mirror=True)
        elif pat["style"] == "stripes":
            for yy in (int(bcy - bry * 0.1), int(bcy + bry * 0.25)):
                for x in range(int(cx - brx), int(cx) + 1):
                    if (x, yy) in body_px and abs(x - cx) > brx * 0.3:
                        p.put(x, yy, pat["color"], z, mirror=True)
        elif pat["style"] == "bands":
            # Armor bands across the back (armadillo, pill bug): dark lines over the upper body.
            # The bands bend down at the sides, like rings around a barrel; short notches between them
            # mark the single plates, so the bands read as armor and not as stripes.
            thick = max(1, int(k + 0.5))
            rows = (bcy - bry * 0.55, bcy - bry * 0.2, bcy + bry * 0.15, bcy + bry * 0.5)
            bend = bry * 0.22
            for i, yy in enumerate(rows):
                for x in range(int(cx - brx), int(cx + brx) + 1):
                    yb = int(yy + bend * ((x - cx) / brx) ** 2)
                    for dy in range(thick):
                        if (x, yb + dy) in body_px:
                            p.put(x, yb + dy, pat["color"], z)
                    nxt = rows[i + 1] if i + 1 < len(rows) else None
                    if nxt is not None and k >= 1.4 and int(round(x - cx)) % 4 == (0 if i % 2 else 2):
                        mid = int((yy + nxt) / 2 + bend * ((x - cx) / brx) ** 2)
                        if (x, mid) in body_px:
                            p.put(x, mid, pat["color"], z)
        elif pat["style"] == "chevrons":
            # Small V marks on the chest, like owl feathers.
            for row, yy in enumerate((bcy + bry * 0.05, bcy + bry * 0.4)):
                for xx in ((cx - brx * 0.3, cx + brx * 0.3 - 2) if row == 0 else (cx - 1,)):
                    for dx, dy in ((0, 0), (1, 1), (2, 0)):
                        q = (int(round(xx + dx)), int(round(yy + dy)))
                        if q in body_px:
                            p.put(q[0], q[1], pat["color"], z)
        elif pat["style"] == "bolt":
            pts = [(cx - 1.5 * k, bcy - 1 * k), (cx + 1 * k, bcy + 1.5 * k), (cx - 1 * k, bcy + 1.5 * k),
                   (cx + 1.5 * k, bcy + 4 * k)]
            mm: set[tuple[int, int]] = set()
            for a, b in zip(pts, pts[1:]):
                mm.update(p.mask_stroke([a, b], 0.6 * k, 0.6 * k))
            p.fill([q for q in mm if q in body_px], pat["color"], z, shade=False)

    if has_head:
        z = p.layer(True)
        p.fill(p.mask_ellipse(cx, fcy, fr, fr * 0.92), head["color"], z, cy=fcy, ry=fr * 0.92)

    if crest["style"] not in ("none", "leaves_back", "spikes_back"):
        z = p.layer(True)
        top = ftop + 0.8 * k
        c = crest["color"]
        if crest["style"] == "spikes":
            for dx, hgt in ((0.0, 4.5), (-fr * 0.45, 3.2)):
                m = p.mask_poly([(cx + dx - 2 * k, top + 1.5 * k), (cx + dx, top - hgt * k), (cx + dx + 2 * k, top + 1.5 * k)])
                p.fill([q for q in m if q[0] <= cx + 0.5], c, z, shade=False, mirror=True)
        elif crest["style"] == "leaves":
            m = p.mask_ellipse(cx - 2.2 * k, top - 2.5 * k, 1.6 * k, 3.4 * k, angle=-0.6)
            p.fill(m, c, z, shade=False, mirror=True)
        elif crest["style"] == "flame":
            m = p.mask_poly([(cx - 3 * k, top + 1.5 * k), (cx - 2.5 * k, top - 2.5 * k), (cx - 1 * k, top - 1 * k),
                             (cx, top - 5.5 * k), (cx + 1 * k, top - 1 * k), (cx + 2.5 * k, top - 2.5 * k),
                             (cx + 3 * k, top + 1.5 * k)])
            p.fill(m, c, z, shade=False)
            p.fill(p.mask_ellipse(cx, top - 0.5 * k, 1.2 * k, 1.6 * k), LIGHT.get(c, "Y"), z, shade=False)
        elif crest["style"] == "bolt":
            pts = [(cx, top + 1 * k), (cx + 2 * k, top - 2 * k), (cx - 1 * k, top - 2.5 * k), (cx + 1 * k, top - 5.5 * k)]
            mm = set()
            for a, b in zip(pts, pts[1:]):
                mm.update(p.mask_stroke([a, b], 0.9 * k, 0.9 * k))
            p.fill(sorted(mm), c, z, shade=False)
        elif crest["style"] == "feathers":
            # Feather tufts at the top corners of the head, like an owl.
            m = p.mask_poly([(cx - fr * 0.95, top + 2 * k), (cx - fr * 0.95, max(1.0, top - 4.2 * k)),
                             (cx - fr * 0.5, top + 1.2 * k)])
            p.fill(m, c, z, shade=False, mirror=True)
        elif crest["style"] == "antlers":
            # Branched antlers: a main beam up and out, with two tines (deer).
            base = (cx - fr * 0.45, top + 1.2 * k)
            tip = (cx - fr * 1.25, max(1.0, top - 7.0 * k))
            mm: set[tuple[int, int]] = set(p.mask_stroke([base, tip], 0.9 * k, 0.6 * k))
            for f in (0.4, 0.75):
                bx_, by_ = base[0] + (tip[0] - base[0]) * f, base[1] + (tip[1] - base[1]) * f
                mm.update(p.mask_stroke([(bx_, by_), (bx_ + 0.6 * k, by_ - 3.2 * k)], 0.7 * k, 0.6 * k))
            p.fill(sorted(q for q in mm if q[0] <= cx - 1 and q[1] >= 1), c, z, shade=False, mirror=True)
        elif crest["style"] == "antennae":
            ty_ = max(2.0 * k, top - 4.5 * k)
            m = p.mask_stroke([(cx - fr * 0.25, top + 1 * k), (cx - fr * 0.55, ty_ + 1 * k)], 0.5 * k, 0.5 * k)
            p.fill([q for q in m if q[0] <= cx], c, z, shade=False, mirror=True)
            p.fill(p.mask_ellipse(cx - fr * 0.58, ty_, 1.2 * k, 1.2 * k), LIGHT.get(c, "Y"), z, shade=False,
                   mirror=True)
        elif crest["style"] == "horns":
            m = p.mask_poly([(cx - fr * 0.55, top + 1 * k), (cx - fr * 0.75, top - 4 * k), (cx - fr * 0.2, top + 0.5 * k)])
            p.fill(m, c, z, shade=False, mirror=True)

    # --- face ---
    eye_y = fcy - fr * 0.05
    ex = max(2.5 * k, fr * 0.42)
    owl_r = max(2.2 * k, fr * 0.3)  # owl eyes: radius, and centers far enough apart not to touch
    owl_dx = max(ex * 0.95, owl_r + 1.6)
    if s["eyes"]["style"] == "owl":
        eye_y = fcy - fr * 0.15
    snout = s["snout"]
    mouth_y = eye_y + max(3.0 * k, fr * 0.5)
    beak_late = None
    if pat["style"] == "facial_disc":
        # A light heart-shaped face around both eyes (owls).
        z = p.layer(False)
        dr = max(2.6 * k, fr * 0.42)
        for side in (-1, 1):
            p.fill(p.mask_ellipse(cx + side * owl_dx, eye_y, dr, dr * 1.05), pat["color"], z, shade=False)
    if snout["style"] in ("beak", "needle"):
        z = p.layer(snout["style"] == "beak")  # a thin needle would vanish under the inner outline
        by0 = eye_y + (owl_r * 0.7 if s["eyes"]["style"] == "owl" else 1.0 * k)
        if snout["style"] == "needle":  # long thin beak pointing down (hummingbird)
            m = p.mask_poly([(cx - 1.2 * k, by0), (cx + 1.2 * k, by0), (cx + 0.2 * k, by0 + 7.5 * k), (cx - 0.2 * k, by0 + 7.5 * k)])
        else:
            m = p.mask_poly([(cx - 1.9 * k, by0), (cx + 1.9 * k, by0), (cx, by0 + 3.6 * k)])
        p.fill(m, snout["color"], z, shade=False)
        beak_late = (m, snout["color"])  # painted again over the eyes, so eye rings never hide it
        mouth_y = -100.0  # the beak is the mouth
    elif snout["style"] == "nose":
        # Big round nose at the end of a short snout (mole, pig, bear), with two nostrils.
        z = p.layer(True)
        ny_ = eye_y + max(3.0 * k, fr * 0.5)
        p.fill(p.mask_ellipse(cx, ny_, 2.4 * k, 1.8 * k), snout["color"], z, shade=False)
        p.put(int(cx) - 1, int(round(ny_)), OUTLINE, z, mirror=True)
        mouth_y = -100.0
    elif snout["style"] == "pointed":
        # Long tapering snout pointing down past the face, dark nose tip (armadillo, shrew, anteater).
        z = p.layer(True)
        sy0 = eye_y + 0.5 * k
        tip_y = min(eye_y + fr * 0.55 + 3.0 * k, h - 3.0)
        top_r = max(2.0 * k, fr * 0.5)
        p.fill(p.mask_poly([(cx - top_r, sy0), (cx + top_r, sy0), (cx + 1.2 * k, tip_y), (cx - 1.2 * k, tip_y)]),
               snout["color"], z, shade=False)
        p.fill(p.mask_ellipse(cx, tip_y - 0.4 * k, 1.6 * k, 1.1 * k), OUTLINE, z, shade=False)
        mouth_y = -100.0
    elif snout["style"] != "none":
        z = p.layer(False)
        srx = fr * (0.42 if snout["style"] == "small" else 0.5)
        sry = fr * (0.3 if snout["style"] == "small" else 0.38)
        scy = eye_y + fr * 0.5
        p.fill(p.mask_ellipse(cx, scy, srx, sry), snout["color"], z, shade=False)
        ny = int(round(scy - sry + 0.5))
        p.put(int(cx), ny, OUTLINE, z, mirror=True)
        mouth_y = scy + sry * 0.35
    z = p.layer(False)
    lx = int(round(cx - ex))
    ey = int(round(eye_y))
    if pat["style"] == "mask":
        face = {q for q in p.px if p.px[q] != OUTLINE}
        for yy in range(ey - 2, ey + 2):
            for xx in range(lx - 2, int(cx) + 1):
                if (xx, yy) in face and abs(xx - cx) > 0.6:
                    p.put(xx, yy, pat["color"], z, mirror=True)
    style = s["eyes"]["style"]

    def sz(n: int) -> int:  # face details grow with the canvas (32x32: unchanged)
        return max(n, int(n * k + 0.5))

    def rect(x0: int, y0: int, ww: int, hh: int, c: str, round_: bool = False) -> None:
        for dx in range(ww):
            for dy in range(hh):
                corner = dx in (0, ww - 1) and dy in (0, hh - 1)
                if not (round_ and corner and ww >= 3 and hh >= 5):
                    p.put(x0 + dx, y0 + dy, c, z, mirror=True)

    if style in ("big", "angry"):
        rect(lx - sz(1), ey - sz(2), sz(3), sz(4), "W", round_=True)
        rect(lx + sz(3) - sz(1) - sz(2), ey + sz(4) - sz(2) - sz(2), sz(2), sz(2), OUTLINE)
        if style == "angry":
            for i in range(sz(3)):
                p.put(lx - sz(1) + i, ey - sz(2) - 2 + (1 if i >= sz(3) // 3 else 0), OUTLINE, z, mirror=True)
    elif style == "shiny":
        # Dark oval eye, 2x4 at 32 px, with a white catch light on the upper left of both eyes (light from the left).
        ew, eh = sz(2), sz(4)
        rect(lx, ey - sz(2), ew, eh, OUTLINE, round_=True)
        top = ey - sz(2) + (1 if eh >= 5 else 0)
        p.put(lx, top, "W", z)
        p.put(w - ew - lx, top, "W", z)
        p.put(lx + ew - 1, ey - sz(2) + eh - 1 - (1 if eh >= 5 else 0), "D", z, mirror=True)
    elif style == "owl":
        # Large round eyes: light ring, yellow iris, dark pupil with a catch light.
        r = owl_r
        for side in (-1, 1):
            exx = cx + side * owl_dx
            p.fill(p.mask_ellipse(exx, eye_y, r, r), "Y", z, shade=False)
            p.fill(p.mask_ellipse(exx, eye_y, r * 0.55, r * 0.55), OUTLINE, z, shade=False)
            p.put(int(round(exx - r * 0.3)), int(round(eye_y - r * 0.3)), "W", z)
            ring = [q for q in p.mask_ellipse(exx, eye_y, r + 0.9, r + 0.9)
                    if q not in set(p.mask_ellipse(exx, eye_y, r, r))]
            for q in ring:
                p.put(q[0], q[1], OUTLINE, z)
    elif style == "cute":
        rect(lx, ey - sz(1), sz(2), sz(3), OUTLINE)
        p.put(lx, ey - sz(1), "W", z, mirror=True)
    else:  # sleepy
        for i in range(sz(3)):
            p.put(lx - sz(1) + i, ey, OUTLINE, z, mirror=True)
        p.put(lx - sz(1), ey - 1, OUTLINE, z, mirror=True)

    if beak_late:
        for q in beak_late[0]:
            p.put(q[0], q[1], beak_late[1], z)
    if pat["style"] == "whiskers":
        # Three whiskers on each side of the snout, reaching past the face (otter, cat, mouse).
        wy = int(round(eye_y + max(2.5 * k, fr * 0.45)))
        x0 = int(round(cx - fr * 0.35))
        for dy in (-1, 0, 1):
            for i in range(int(fr * 0.75) + 2):
                p.put(x0 - i, wy + dy + (dy * i) // 4, pat["color"], z, mirror=True)
    if pat["style"] == "cheeks":
        cyc = ey + sz(2)
        for dx in range(-sz(2), 0):
            for dy in range(sz(1)):
                p.put(lx + dx, cyc + dy, pat["color"], z, mirror=True)
    my = int(round(mouth_y))
    mx = int(cx)  # left of the two middle columns
    mstyle = s["mouth"]["style"] if mouth_y > 0 else "none"
    if mstyle in ("smile", "fangs"):
        p.put(mx, my, OUTLINE, z, mirror=True)
        p.put(mx - 1, my - 1, OUTLINE, z, mirror=True)
        if k >= 1.4:  # wider smile on bigger canvases
            p.put(mx - 1, my, OUTLINE, z, mirror=True)
            p.put(mx - 2, my - 1, OUTLINE, z, mirror=True)
        if mstyle == "fangs":
            p.put(mx - 1, my, "W", z, mirror=True)
    elif mstyle == "open":
        p.put(mx, my, "R", z, mirror=True)
        p.put(mx, my + 1, "R", z, mirror=True)
        p.put(mx - 1, my, OUTLINE, z, mirror=True)
        p.put(mx, my - 1, OUTLINE, z, mirror=True)
    elif mstyle == "beak":
        p.put(mx, my - 1, "Y", z, mirror=True)
        p.put(mx - 1, my - 1, "Y", z, mirror=True)
        p.put(mx, my, "O", z, mirror=True)

    # --- extras ---
    if ex_s["style"] not in ("none", "shell"):
        c = ex_s["color"]
        if ex_s["style"] == "halo":
            # A glowing ring resting on top of the head.
            z = p.layer(True)
            hy = max(2.0 * k, ftop - 0.8 * k)
            ring = [q for q in p.mask_ellipse(cx, hy, fr * 0.7, 1.6 * k)
                    if ((q[0] - cx) / (fr * 0.7 - 1.1 * k)) ** 2 + ((q[1] - hy) / max(0.5, 0.6 * k)) ** 2 > 1]
            p.fill(ring, c, z, shade=False)
        elif ex_s["style"] == "bubble":
            z = p.layer(True)
            r = 3.6 * k
            by = max(r + 1, ftop - r + 0.5 * k)
            p.fill(p.mask_ellipse(cx, by, r, r), c, z, shade=False)
            p.fill(p.mask_ellipse(cx - r * 0.4, by - r * 0.4, 0.9 * k, 0.9 * k), "W", z, shade=False)
        elif ex_s["style"] == "flower":
            z = p.layer(True)
            fy = ftop - 1.2 * k
            for dx, dy in ((-1.6, 0), (1.6, 0), (0, -1.6), (0, 1.2)):
                p.fill(p.mask_ellipse(cx + dx * k, fy + dy * k, 1.3 * k, 1.3 * k), c, z, shade=False)
            p.fill(p.mask_ellipse(cx, fy, 0.9 * k, 0.9 * k), "Y", z, shade=False)
        elif ex_s["style"] in ("tentacles", "bolt_tentacles"):
            z = p.layer(True)
            for x0 in (cx - brx * 0.7, cx - brx * 0.25):
                if ex_s["style"] == "tentacles":
                    pts = [(x0, bottom - 1 * k), (x0 - 1.2 * k, bottom + 3 * k), (x0 + 0.5 * k, bottom + 6 * k),
                           (x0 - 0.8 * k, bottom + 9 * k)]
                else:
                    pts = [(x0, bottom - 1 * k), (x0 - 2 * k, bottom + 3 * k), (x0 + 1 * k, bottom + 5 * k),
                           (x0 - 1.5 * k, bottom + 9 * k)]
                mm = set()
                for a, b in zip(pts, pts[1:]):
                    mm.update(p.mask_stroke([a, b], 0.9 * k, 0.7 * k))
                p.fill(sorted(q for q in mm if q[0] <= cx), c, z, shade=False, mirror=True)
        elif ex_s["style"] == "sparks":
            # Small lightning sparks that grow out of the upper body sides (attached, no loose pixels).
            z = p.layer(True)
            a = math.radians(215)
            sx, sy = cx + math.cos(a) * brx, bcy + math.sin(a) * bry
            pts = [(sx + 0.5 * k, sy + 0.5 * k), (sx - 2.2 * k, sy - 1.2 * k), (sx - 1.2 * k, sy - 2.2 * k),
                   (sx - 3.8 * k, sy - 3.8 * k)]
            mm = set()
            for a1, b1 in zip(pts, pts[1:]):
                mm.update(p.mask_stroke([a1, b1], 0.7 * k, 0.7 * k))
            p.fill(sorted(q for q in mm if q[0] <= cx), c, z, shade=False, mirror=True)

    return p.finish(), notes


def describe(spec: dict[str, Any]) -> str:
    s, _ = normalize_spec(spec)
    parts = [f"{k}={v.get('style') or v.get('shape') or v.get('size')}" for k, v in s.items()
             if (v.get("style") or v.get("size")) not in ("none",)]
    return ", ".join(parts)
