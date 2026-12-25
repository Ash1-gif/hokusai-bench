"""Vector design (Suite F): read SVG safely, render a subset with Pillow, grade by rules.

Supported: svg, g, rect, circle, ellipse, line, polyline, polygon, path (M L H V C S Q T A Z, absolute
and relative), text; attributes fill, stroke, stroke-width, opacity, style="…", transform (translate,
scale, rotate, matrix). Gradients count as their first stop colour. Scripts, external images,
foreignObject and event handlers are not allowed (they would not be a design, and they are unsafe).
"""

from __future__ import annotations

import colorsys
import io
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

from PIL import Image, ImageDraw, ImageFont

NS = re.compile(r"^\{[^}]*\}")
NAMED = {
    "black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000", "blue": "#0000ff",
    "yellow": "#ffff00", "orange": "#ffa500", "purple": "#800080", "pink": "#ffc0cb", "gray": "#808080",
    "grey": "#808080", "brown": "#a52a2a", "cyan": "#00ffff", "magenta": "#ff00ff", "lime": "#00ff00",
    "navy": "#000080", "teal": "#008080", "gold": "#ffd700", "silver": "#c0c0c0", "maroon": "#800000",
    "olive": "#808000", "skyblue": "#87ceeb", "darkgreen": "#006400", "lightblue": "#add8e6",
    "darkblue": "#00008b", "lightgray": "#d3d3d3", "darkgray": "#a9a9a9", "beige": "#f5f5dc",
    "coral": "#ff7f50", "salmon": "#fa8072", "tomato": "#ff6347", "crimson": "#dc143c", "indigo": "#4b0082",
    "violet": "#ee82ee", "turquoise": "#40e0d0", "khaki": "#f0e68c", "tan": "#d2b48c",
}
FORBIDDEN = {"script", "foreignObject", "image", "iframe", "object", "embed", "use"}
SHAPES = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text"}
MAX_BYTES = 30_000


class SvgError(ValueError):
    pass


def parse_color(value: str | None, defs: dict[str, str]) -> tuple[int, int, int] | None:
    if value is None:
        return None
    v = value.strip().lower()
    if v in ("none", "transparent", ""):
        return None
    m = re.match(r"url\(#([^)]+)\)", v)
    if m:
        v = defs.get(m.group(1), "#888888")
    v = NAMED.get(v, v)
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        return tuple(int(c * 2, 16) for c in v[1:])  # type: ignore[return-value]
    if re.fullmatch(r"#[0-9a-f]{6}", v):
        return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]
    m = re.fullmatch(r"rgba?\(\s*([\d.]+%?)\s*,\s*([\d.]+%?)\s*,\s*([\d.]+%?)(?:\s*,\s*[\d.]+)?\s*\)", v)
    if m:
        return tuple(round(float(x[:-1]) * 2.55) if x.endswith("%") else round(float(x))  # type: ignore[return-value]
                     for x in m.groups())
    if v == "currentcolor":
        return (0, 0, 0)
    return None


def color_family(rgb: tuple[int, int, int]) -> str:
    """Coarse colour name for briefs ("yellow sun"): hue band, or white/gray/black."""
    r, g, b = (c / 255 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.18 or l > 0.93 or l < 0.08:
        return "white" if l > 0.8 else "black" if l < 0.2 else "gray"
    deg = h * 360
    if l < 0.32 and 15 <= deg < 50:
        return "brown"
    for limit, name in ((15, "red"), (42, "orange"), (68, "yellow"), (165, "green"), (195, "cyan"),
                        (255, "blue"), (290, "purple"), (340, "pink"), (361, "red")):
        if deg < limit:
            return name
    return "red"


# -- geometry -----------------------------------------------------------------------------------
Matrix = tuple[float, float, float, float, float, float]  # a b c d e f (SVG order)
IDENT: Matrix = (1, 0, 0, 1, 0, 0)


def mul(m: Matrix, n: Matrix) -> Matrix:
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (a * a2 + c * b2, b * a2 + d * b2, a * c2 + c * d2, b * c2 + d * d2,
            a * e2 + c * f2 + e, b * e2 + d * f2 + f)


def parse_transform(text: str | None) -> Matrix:
    m = IDENT
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = [float(x) for x in re.findall(r"-?[\d.]+(?:e-?\d+)?", args)]
        if name == "translate" and v:
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale" and v:
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate" and v:
            a = math.radians(v[0])
            r = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            if len(v) == 3:
                t = mul(mul((1, 0, 0, 1, v[1], v[2]), r), (1, 0, 0, 1, -v[1], -v[2]))
            else:
                t = r
        elif name == "matrix" and len(v) == 6:
            t = tuple(v)  # type: ignore[assignment]
        else:
            continue
        m = mul(m, t)  # type: ignore[arg-type]
    return m


def apply(m: Matrix, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def path_polys(d: str) -> list[list[tuple[float, float]]]:
    """Flatten an SVG path into polygons (curves sampled)."""
    toks = TOKEN.findall(d or "")
    polys: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    x = y = sx = sy = 0.0
    last_ctrl: tuple[float, float] | None = None
    cmd = ""
    i = 0

    def nums(n: int) -> list[float]:
        nonlocal i
        out = [float(t) for t in toks[i:i + n]]
        if len(out) < n or any(re.fullmatch(r"[A-Za-z]", t) for t in toks[i:i + n]):
            raise SvgError("Pfad unvollständig")
        i += n
        return out

    while i < len(toks):
        if re.fullmatch(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
        elif not cmd:
            raise SvgError("Pfad beginnt nicht mit einem Befehl")
        rel = cmd.islower()
        C = cmd.upper()
        if C == "Z":
            if cur:
                polys.append(cur)
            cur = []
            x, y = sx, sy
            last_ctrl = None
            cmd = ""
            continue
        if C == "M":
            px, py = nums(2)
            x, y = (x + px, y + py) if rel else (px, py)
            if cur:
                polys.append(cur)
            cur = [(x, y)]
            sx, sy = x, y
            cmd = "l" if rel else "L"
            last_ctrl = None
            continue
        if C in ("L", "H", "V"):
            if C == "L":
                px, py = nums(2)
                x, y = (x + px, y + py) if rel else (px, py)
            elif C == "H":
                (px,) = nums(1)
                x = x + px if rel else px
            else:
                (py,) = nums(1)
                y = y + py if rel else py
            cur.append((x, y))
            last_ctrl = None
            continue
        if C in ("C", "S", "Q", "T"):
            if C == "C":
                v = nums(6)
                c1, c2, end = v[0:2], v[2:4], v[4:6]
            elif C == "S":
                v = nums(4)
                c1 = [2 * x - last_ctrl[0], 2 * y - last_ctrl[1]] if last_ctrl else [x, y]
                c2, end = v[0:2], v[2:4]
                if rel:
                    c1 = [c1[0] - x, c1[1] - y]
            elif C == "Q":
                v = nums(4)
                c1, end = v[0:2], v[2:4]
                c2 = None
            else:
                v = nums(2)
                c1 = [2 * x - last_ctrl[0], 2 * y - last_ctrl[1]] if last_ctrl else [x, y]
                if rel:
                    c1 = [c1[0] - x, c1[1] - y]
                end, c2 = v, None
            if rel:
                c1 = [x + c1[0], y + c1[1]]
                c2 = [x + c2[0], y + c2[1]] if c2 else None
                end = [x + end[0], y + end[1]]
            for k in range(1, 13):
                t = k / 12
                if c2:
                    px = (1 - t) ** 3 * x + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t ** 3 * end[0]
                    py = (1 - t) ** 3 * y + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t ** 3 * end[1]
                else:
                    px = (1 - t) ** 2 * x + 2 * (1 - t) * t * c1[0] + t * t * end[0]
                    py = (1 - t) ** 2 * y + 2 * (1 - t) * t * c1[1] + t * t * end[1]
                cur.append((px, py))
            last_ctrl = (c2 or c1)[0], (c2 or c1)[1]
            x, y = end
            continue
        if C == "A":
            rx, ry, rot, large, sweep, ex, ey = nums(7)
            if rel:
                ex, ey = x + ex, y + ey
            cur += _arc(x, y, rx, ry, rot, bool(large), bool(sweep), ex, ey)
            x, y = ex, ey
            last_ctrl = None
            continue
    if cur:
        polys.append(cur)
    return polys


def _arc(x1: float, y1: float, rx: float, ry: float, rot: float, large: bool, sweep: bool,
         x2: float, y2: float) -> list[tuple[float, float]]:
    """Endpoint arc (SVG spec F.6) sampled into points."""
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [(x2, y2)]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(rot)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        coef = -coef
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2

    def ang(ux: float, uy: float, vx: float, vy: float) -> float:
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    n = max(4, int(abs(dt) / (math.pi / 16)))
    pts = []
    for k in range(1, n + 1):
        t = t1 + dt * k / n
        px, py = rx * math.cos(t), ry * math.sin(t)
        pts.append((cp * px - sp * py + cx, sp * px + cp * py + cy))
    return pts


# -- document -----------------------------------------------------------------------------------
@dataclass
class Item:
    tag: str
    polys: list[list[tuple[float, float]]]
    fill: tuple[int, int, int] | None
    stroke: tuple[int, int, int] | None
    stroke_width: float
    opacity: float
    closed: bool = True
    text: str = ""
    font_size: float = 16.0
    anchor: str = "ls"  # Pillow: l, m, r for the side, s = baseline, m = middle


@dataclass
class Doc:
    viewbox: tuple[float, float, float, float]
    items: list[Item] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    size_bytes: int = 0


def _style(el: ET.Element, inherited: dict[str, str]) -> dict[str, str]:
    st = dict(inherited)
    for key in ("fill", "stroke", "stroke-width", "opacity", "fill-opacity", "font-size", "text-anchor", "dominant-baseline"):
        if el.get(key) is not None:
            st[key] = el.get(key)  # type: ignore[assignment]
    for part in (el.get("style") or "").split(";"):
        k, _, v = part.partition(":")
        if k.strip() and v.strip():
            st[k.strip()] = v.strip()
    return st


def _f(v: Any, default: float = 0.0) -> float:
    try:
        return float(re.sub(r"(px|pt)$", "", str(v).strip()))
    except (TypeError, ValueError):
        return default


def extract_svg(text: str) -> str | None:
    """The SVG from an answer: a ```svg block, else the first <svg …>…</svg>."""
    m = re.search(r"```(?:svg|xml|html)?\s*\n(<svg.*?</svg>)\s*```", text, re.S | re.I)
    if m:
        return m.group(1)
    m = re.search(r"<svg\b.*?</svg>", text, re.S | re.I)
    return m.group(0) if m else None


def _percent(el: ET.Element, w: float, h: float) -> None:
    """x="50%" is half the picture. Without this it was not understood and silently became 0."""
    size = {**dict.fromkeys(("x", "cx", "x1", "x2", "width", "rx"), w), **dict.fromkeys(("y", "cy", "y1", "y2", "height", "ry"), h),
            "r": math.sqrt((w * w + h * h) / 2)}
    for key, whole in size.items():
        value = (el.get(key) or "").strip()
        if value.endswith("%"):
            el.set(key, str(_f(value[:-1]) / 100 * whole))


def load(svg: str) -> Doc:
    raw = svg.encode()
    if len(raw) > MAX_BYTES:
        raise SvgError(f"SVG größer als {MAX_BYTES // 1000} KB")
    if re.search(r"<!DOCTYPE|<!ENTITY", svg, re.I):
        raise SvgError("DOCTYPE/ENTITY nicht erlaubt")
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        raise SvgError(f"kein gültiges XML ({exc})") from None
    if NS.sub("", root.tag) != "svg":
        raise SvgError("Wurzel ist kein <svg>")
    vb = [_f(v) for v in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if v]
    problems = []
    if len(vb) != 4 or vb[2] <= 0 or vb[3] <= 0:
        w, h = _f(root.get("width"), 0), _f(root.get("height"), 0)
        if w <= 0 or h <= 0:
            raise SvgError("weder viewBox noch width/height")
        vb = [0, 0, w, h]
        problems.append("keine viewBox (skaliert schlecht)")
    doc = Doc(viewbox=tuple(vb), size_bytes=len(raw))  # type: ignore[arg-type]

    defs: dict[str, str] = {}
    for el in root.iter():
        tag = NS.sub("", el.tag)
        if tag in ("linearGradient", "radialGradient") and el.get("id"):
            stop = next((s for s in el if NS.sub("", s.tag) == "stop"), None)
            if stop is not None:
                st = _style(stop, {})
                defs[el.get("id")] = st.get("stop-color", "#888888")  # type: ignore[index]

    def walk(el: ET.Element, m: Matrix, st: dict[str, str]) -> None:
        tag = NS.sub("", el.tag)
        if tag in FORBIDDEN:
            problems.append(f"<{tag}> nicht erlaubt")
            return
        for k in el.attrib:
            if k.lower().startswith("on") or (k.endswith("href") and not str(el.get(k)).startswith("#")):
                problems.append(f"Attribut {k} nicht erlaubt")
        if tag in ("defs", "linearGradient", "radialGradient", "clipPath", "mask", "style", "title", "desc"):
            return
        m = mul(m, parse_transform(el.get("transform")))
        st = _style(el, st)
        if tag in SHAPES:
            _percent(el, vb[2], vb[3])
            item = _shape(tag, el, m, st, defs)
            if item:
                doc.items.append(item)
                if item.text:
                    doc.texts.append(item.text)
        for child in el:
            walk(child, m, st)

    walk(root, IDENT, {"fill": "#000000"})
    doc.problems = problems
    return doc


def _shape(tag: str, el: ET.Element, m: Matrix, st: dict[str, str], defs: dict[str, str]) -> Item | None:
    g = lambda k, d=0.0: _f(el.get(k), d)  # noqa: E731
    closed = True
    text = ""
    if tag == "rect":
        x, y, w, h = g("x"), g("y"), g("width"), g("height")
        if w <= 0 or h <= 0:
            return None
        rx, ry = el.get("rx"), el.get("ry")  # one of the two alone counts for both
        rx, ry = min(w / 2, max(0.0, _f(rx if rx is not None else ry))), min(h / 2, max(0.0, _f(ry if ry is not None else rx)))
        if rx and ry:
            corners = ((x + w - rx, y + ry, -90), (x + w - rx, y + h - ry, 0), (x + rx, y + h - ry, 90), (x + rx, y + ry, 180))
            polys = [[(cx + rx * math.cos(math.radians(a + d)), cy + ry * math.sin(math.radians(a + d))) for cx, cy, a in corners for d in range(0, 91, 10)]]
        else:
            polys = [[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]]
    elif tag in ("circle", "ellipse"):
        cx, cy = g("cx"), g("cy")
        rx = g("r") if tag == "circle" else g("rx")
        ry = g("r") if tag == "circle" else g("ry")
        if rx <= 0 or ry <= 0:
            return None
        polys = [[(cx + rx * math.cos(t), cy + ry * math.sin(t)) for t in (2 * math.pi * k / 48 for k in range(48))]]
    elif tag == "line":
        polys = [[(g("x1"), g("y1")), (g("x2"), g("y2"))]]
        closed = False
    elif tag in ("polyline", "polygon"):
        vals = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?", el.get("points") or "")]
        pts = list(zip(vals[0::2], vals[1::2]))
        if len(pts) < 2:
            return None
        polys = [pts]
        closed = tag == "polygon"
    elif tag == "path":
        polys = [p for p in path_polys(el.get("d") or "") if len(p) >= 2]
    else:  # text
        text = "".join(el.itertext()).strip()
        if not text:
            return None
        polys = [[(g("x"), g("y"))]]
    polys = [[apply(m, x, y) for x, y in p] for p in polys]
    scale = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0
    fill = parse_color(st.get("fill"), defs)
    stroke = parse_color(st.get("stroke"), defs)
    opacity = _f(st.get("opacity", 1), 1.0) * _f(st.get("fill-opacity", 1), 1.0)
    if tag in ("line", "polyline") and stroke is None:
        stroke = fill if tag == "polyline" else None
    return Item(tag, polys, fill if closed or tag == "polyline" else None, stroke,
                _f(st.get("stroke-width", 1), 1.0) * scale, max(0.0, min(1.0, opacity)), closed, text,
                _f(st.get("font-size", 16), 16.0) * scale,
                {"middle": "m", "end": "r"}.get(st.get("text-anchor", ""), "l")
                + ("m" if st.get("dominant-baseline") in ("middle", "central") else "s"))


def render(doc: Doc, size: int = 256, background: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    """Rasterise (4× supersampled). The viewBox fills the square, aspect kept, centred."""
    ss = 4
    S = size * ss
    img = Image.new("RGBA", (S, S), background + (255,))
    vx, vy, vw, vh = doc.viewbox
    k = S / max(vw, vh)
    ox, oy = (S - vw * k) / 2 - vx * k, (S - vh * k) / 2 - vy * k

    def T(p: tuple[float, float]) -> tuple[float, float]:
        return (ox + p[0] * k, oy + p[1] * k)

    for it in doc.items:
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        dr = ImageDraw.Draw(layer)
        alpha = round(255 * it.opacity)
        if it.tag == "text":
            try:
                font = ImageFont.load_default(max(8, it.font_size * k))
            except TypeError:  # very old Pillow
                font = ImageFont.load_default()
            if it.fill:
                x, y = T(it.polys[0][0])
                dr.text((x, y), it.text, fill=it.fill + (alpha,), font=font, anchor=it.anchor)
        else:
            for poly in it.polys:
                pts = [T(p) for p in poly]
                if it.fill and len(pts) >= 3:
                    dr.polygon(pts, fill=it.fill + (alpha,))
                if it.stroke and it.stroke_width > 0:
                    w = max(1, round(it.stroke_width * k))
                    dr.line(pts + ([pts[0]] if it.closed else []), fill=it.stroke + (alpha,), width=w, joint="curve")
        img = Image.alpha_composite(img, layer)
    return img.convert("RGB").resize((size, size), Image.LANCZOS)


def png(doc: Doc, size: int = 256) -> bytes:
    buf = io.BytesIO()
    render(doc, size).save(buf, "PNG")
    return buf.getvalue()


# -- grading ------------------------------------------------------------------------------------
def _lum(c: tuple[int, int, int]) -> float:
    def ch(v: int) -> float:
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def colors_used(doc: Doc) -> set[tuple[int, int, int]]:
    out = set()
    for it in doc.items:
        for c in (it.fill, it.stroke if it.stroke_width > 0 else None):
            if c:
                out.add(c)
    return out


def _area(it: Item) -> float:
    total = 0.0
    for poly in it.polys:
        if len(poly) >= 3:
            total += abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))) / 2
    return total


def _bbox(it: Item) -> tuple[float, float, float, float]:
    xs = [x for p in it.polys for x, _ in p]
    ys = [y for p in it.polys for _, y in p]
    return (min(xs), min(ys), max(xs), max(ys))


def _sel(doc: Doc, sel: dict[str, Any], min_area: float = 0.0) -> list[int]:
    """Indexes of items matching a selector (tag, colour family, share of the canvas)."""
    tags = sel.get("tag") or list(SHAPES)
    tags = tags if isinstance(tags, list) else [tags]
    fams = sel.get("color")
    fams = fams if isinstance(fams, list) or fams is None else [fams]
    vw, vh = doc.viewbox[2], doc.viewbox[3]
    out = []
    for i, it in enumerate(doc.items):
        if it.tag not in tags:
            continue
        if fams and not any(c and color_family(c) in fams for c in (it.fill, it.stroke)):
            continue
        if min_area and it.tag != "text" and _area(it) < min_area * vw * vh:
            continue
        out.append(i)
    return out


def _bars(doc: Doc, r: dict[str, Any]) -> bool:
    """Bars from left to right: right number, same width, same baseline, heights in the ratio of the values (5 %)."""
    want = [float(v) for v in r["bars"]]
    boxes = sorted(_bbox(doc.items[i]) for i in _sel(doc, r))
    if len(boxes) != len(want):
        return False
    widths, heights, feet = [b[2] - b[0] for b in boxes], [b[3] - b[1] for b in boxes], [b[3] for b in boxes]
    if min(widths) <= 0 or min(heights) <= 0:
        return False
    apart = all(a[2] <= b[0] + 0.5 for a, b in zip(boxes, boxes[1:]))
    unit = sum(heights) / sum(want)
    return (apart and max(widths) - min(widths) <= 0.05 * max(widths) and max(feet) - min(feet) <= 0.01 * doc.viewbox[3]
            and all(abs(h - v * unit) <= 0.05 * max(want) * unit for h, v in zip(heights, want)))


def _tallest(doc: Doc, r: dict[str, Any]) -> bool:
    """Exactly one item has this colour, and none of the others is higher."""
    marked = _sel(doc, r)
    height = lambda i: (b := _bbox(doc.items[i]))[3] - b[1]  # noqa: E731
    return len(marked) == 1 and all(height(marked[0]) > height(i) for i in _sel(doc, r["tallest_of"]) if i != marked[0])


def _polar(doc: Doc, i: int) -> tuple[float, float, float]:
    """Clock angle of an item's far end (0 = up, clockwise), and how close and how far it is from the middle of the picture (share of the width)."""
    vx, vy, vw, vh = doc.viewbox
    pts = [(x - vx - vw / 2, y - vy - vh / 2) for poly in doc.items[i].polys for x, y in poly]
    dist = [math.hypot(x, y) for x, y in pts]
    far = max(dist)
    ends = [p for p, d in zip(pts, dist) if d >= 0.97 * far]  # both corners of a flat end count
    x, y = sum(p[0] for p in ends) / len(ends), sum(p[1] for p in ends) / len(ends)
    return math.degrees(math.atan2(x, -y)) % 360, min(dist) / vw, far / vw


def _off(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def _hand(doc: Doc, r: dict[str, Any]) -> bool:
    """One item of this colour starts at the middle and points to the angle."""
    hands = [p for i in _sel(doc, r) if (p := _polar(doc, i))[1] <= 0.08 and p[2] >= 0.12]
    return len(hands) == 1 and _off(hands[0][0], float(r["hand"])) <= 4 and \
        ("longer_than" not in r or any(hands[0][2] > 1.1 * p[2] for i in _sel(doc, r["longer_than"]) if (p := _polar(doc, i))[1] <= 0.08 and p[2] >= 0.12))


def _ticks(doc: Doc, r: dict[str, Any]) -> bool:
    """n marks around the middle, one at every n-th part of the circle, all at the same distance."""
    n = int(r["ticks"])
    marks = [p for i in _sel(doc, r) if (p := _polar(doc, i))[1] >= 0.2 and p[2] - p[1] <= 0.2]
    return len(marks) == n and all(any(_off(p[0], k * 360 / n) <= 3 for p in marks) for k in range(n)) and \
        max(p[2] for p in marks) - min(p[2] for p in marks) <= 0.03


def _text_box(it: Item) -> tuple[float, float, float, float]:
    """Where the letters are. SVG gives only the start point, the font of the renderer gives the length."""
    try:
        box = ImageFont.load_default(100).getbbox(it.text, anchor=it.anchor)
    except TypeError:  # very old Pillow
        box = (0, -70, 55 * len(it.text), 0)
    x, y = it.polys[0][0]
    return tuple(o + v * it.font_size / 100 for o, v in zip((x, y, x, y), box))  # type: ignore[return-value]


def _in_frame(doc: Doc, box: tuple[float, float, float, float]) -> bool:
    vx, vy, vw, vh = doc.viewbox
    slack = 0.01 * vw  # fonts differ a little in width
    return box[0] >= vx - slack and box[1] >= vy - slack and box[2] <= vx + vw + slack and box[3] <= vy + vh + slack


def _text(doc: Doc, r: dict[str, Any]) -> bool:
    """The words are there and not cut off. Optional: in the middle, below another shape."""
    vx, _, vw, _ = doc.viewbox
    for it in doc.items:
        if it.tag != "text" or r["text"].lower() not in it.text.lower():
            continue
        box = _text_box(it)
        if not _in_frame(doc, box) or r.get("centered") and abs((box[0] + box[2]) / 2 - vx - vw / 2) > 0.08 * vw:
            continue
        if "below" in r and not any((box[1] + box[3]) / 2 > _bbox(doc.items[i])[3] for i in _sel(doc, r["below"])):
            continue
        return True
    return False


def _requirement(doc: Doc, r: dict[str, Any]) -> bool:
    for key, check in (("bars", _bars), ("tallest_of", _tallest), ("hand", _hand), ("ticks", _ticks)):
        if key in r:
            return check(doc, r)
    if "text" in r:
        return _text(doc, r)
    if "front" in r:  # "sun behind the cloud": back drawn first, boxes overlap noticeably
        for b in _sel(doc, r["back"]):
            bx0, by0, bx1, by1 = _bbox(doc.items[b])
            for f in _sel(doc, r["front"]):
                if f <= b:
                    continue
                fx0, fy0, fx1, fy1 = _bbox(doc.items[f])
                ox, oy = min(bx1, fx1) - max(bx0, fx0), min(by1, fy1) - max(by0, fy0)
                least = min((bx1 - bx0) * (by1 - by0), (fx1 - fx0) * (fy1 - fy0))  # a small window on a large rocket counts
                if ox > 0 and oy > 0 and ox * oy >= 0.15 * max(1e-9, least):
                    return True
        return False
    return len(_sel(doc, r, float(r.get("min_area", 0)))) >= int(r.get("min", 1))


def grade(svg: str | None, args: dict[str, Any]) -> dict[str, Any]:
    """0–100: valid 10, clean 10, colours 5, brief 45, legible at 32 px 15, inside the frame 5,
    balance (or symmetry, if asked) 10. A brief with something missing never passes: at most 60, the less of the brief is there the lower."""
    if not svg:
        return {"score": 0.0, "parts": {}, "notes": ["kein SVG in der Antwort"], "png": None}
    try:
        doc = load(svg)
    except SvgError as exc:
        return {"score": 0.0, "parts": {}, "notes": [f"SVG nicht lesbar: {exc}"], "png": None}
    notes: list[str] = []
    parts: dict[str, float] = {}
    parts["gültig"] = 10.0 if not any("viewBox" in p for p in doc.problems) else 6.0
    unsafe = [p for p in doc.problems if "nicht erlaubt" in p]
    parts["sauber"] = 0.0 if unsafe else 10.0
    notes += unsafe[:3]
    if not doc.items:
        return {"score": round(sum(parts.values()) * 0.3, 1), "parts": parts, "notes": notes + ["keine Formen"],
                "png": png(doc)}

    used = colors_used(doc)
    max_colors = int(args.get("max_colors", 6))
    parts["Farben"] = 5.0 if len(used) <= max_colors else max(0.0, 5.0 - 1.5 * (len(used) - max_colors))
    if len(used) > max_colors:
        notes.append(f"{len(used)} Farben, höchstens {max_colors} verlangt")

    reqs = args.get("requirements", [])
    got = 0
    for r in reqs:
        ok = _requirement(doc, r)
        got += ok
        if not ok:
            notes.append(f"{r['label']} fehlt")
    parts["Auftrag"] = round(45.0 * got / len(reqs), 1) if reqs else 45.0

    small = render(doc, 32)
    px = list(small.get_flattened_data() if hasattr(small, "get_flattened_data") else small.getdata())
    bg = (255, 255, 255)
    ink = [p for p in px if sum(abs(a - b) for a, b in zip(p, bg)) > 40]
    cover = len(ink) / len(px)
    if ink:
        dark = min(ink, key=_lum)
        light = max(px, key=_lum)
        contrast = (_lum(light) + 0.05) / (_lum(dark) + 0.05)
    else:
        contrast = 1.0
    leg = 15.0
    if not 0.08 <= cover <= 0.92:
        leg -= 8
        notes.append(f"bei 32 px kaum erkennbar (Fläche {cover:.0%})")
    if contrast < 3:
        leg -= 7
        notes.append(f"zu wenig Kontrast (1:{contrast:.1f})")
    parts["lesbar 32 px"] = max(0.0, leg)

    vx, vy, vw, vh = doc.viewbox
    allpts = [p for it in doc.items if it.tag != "text" for poly in it.polys for p in poly]
    if allpts:
        out = sum(1 for x, y in allpts if not (vx - 0.5 <= x <= vx + vw + 0.5 and vy - 0.5 <= y <= vy + vh + 0.5))
        parts["im Rahmen"] = round(5.0 * (1 - out / len(allpts)), 1)
        if out:
            notes.append("Teile ragen über den Rand")
    else:
        parts["im Rahmen"] = 5.0

    big = render(doc, 128).convert("L")
    w, h = big.size
    data = list(big.get_flattened_data() if hasattr(big, "get_flattened_data") else big.getdata())
    if args.get("symmetric"):
        same = sum(1 for y in range(h) for x in range(w // 2)
                   if abs(data[y * w + x] - data[y * w + w - 1 - x]) < 40)
        sym = same / (h * (w // 2))
        parts["Symmetrie"] = round(10.0 * max(0.0, (sym - 0.6) / 0.35) if sym < 0.95 else 10.0, 1)
        if sym < 0.9:
            notes.append(f"nicht symmetrisch ({sym:.0%})")
    else:
        mass = [(x, y) for y in range(h) for x in range(w) if data[y * w + x] < 235]
        if mass:
            cx = sum(x for x, _ in mass) / len(mass) / w
            cy = sum(y for _, y in mass) / len(mass) / h
            off = math.hypot(cx - 0.5, cy - 0.5)
            parts["Balance"] = round(10.0 * max(0.0, 1 - max(0.0, off - 0.08) / 0.25), 1)
            if off > 0.15:
                notes.append("Motiv nicht mittig")
        else:
            parts["Balance"] = 0.0
    score = round(sum(parts.values()), 1)
    if reqs and got < len(reqs):
        score = min(score, round(25 + 40 * got / len(reqs), 1), 60.0)
    if unsafe:
        score = min(score, 30.0)
    return {"score": score, "parts": parts, "notes": notes, "png": png(doc)}
