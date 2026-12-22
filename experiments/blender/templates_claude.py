"""Templates written by Claude (author: claude-opus-5-6), as parts lists in the format of blueprint.py.

  .venv/bin/python experiments/blender/templates_claude.py OUT_DIR [NAME ...]   # build and render for a look
"""

import sys
from pathlib import Path

from blueprint import SIZE_FIELDS, build
from host import Blender

AUTHOR = "claude-opus-5-6"
DARK, GLASS, WHITE, WOOD = "#2b2b2b", "#8fc7e8", "#f4f4f0", "#8a5a33"
T: dict[str, list[dict]] = {}


def P(name: str, shape: str, size: tuple, color: str, on: str = "ground", side: str = "top", shift: list | None = None, **more) -> dict:
    p = {"name": name, "shape": shape, **dict(zip(SIZE_FIELDS[shape], size)), "color": color, "on": on, "side": side, **more}
    return {**p, "shift": shift} if shift else p


R, STEEL, GLOW = "#c8202a", "#d9dde0", "#fff3b0"
# level: detail level from which a part is visible (1 Ripple, 2 Wave, 3 Surge, 4 The Great Wave), 1 if left out.
T["fireengine"] = [
    P("chassis", "box", (5, 1.9, .35), DARK), P("cab", "box", (1.4, 2, 1.6), R, "chassis", "top", [1.75, 0, 0]),
    P("body", "box", (3.3, 2, 1.5), R, "chassis", "top", [-.7, 0, 0]),
    *[P(f"wheel_{s}_{i}", "cylinder", (.9, .3), "#1a1a1a", "chassis", s, [x, 0, -.1], points="front") for s in ("front", "back") for i, x in enumerate((-1.5, 1.6))],
    P("windscreen", "box", (.04, 1.7, .6), GLASS, "cab", "right", [0, 0, .3], level=2),
    P("window_front", "box", (.8, .04, .6), GLASS, "cab", "front", [0, 0, .3], level=2), P("window_back", "box", (.8, .04, .6), GLASS, "cab", "back", [0, 0, .3], level=2),
    *[P(f"stripe_{s}", "box", (3.3, .03, .18), WHITE, "body", s, [0, 0, -.4], level=2) for s in ("front", "back")],
    *[P(f"locker_{s}_{i}", "box", (.85, .03, .7), "#c3c8cc", "body", s, [x, 0, .2], level=2) for s in ("front", "back") for i, x in enumerate((-1.05, 0, 1.05))],
    *[P(f"rail_{i}", "box", (3.6, .08, .12), STEEL, "body", "top", [0, y, 0], level=2) for i, y in enumerate((-.28, .28))],
    *[P(f"rung_{i}", "box", (.08, .5, .07), STEEL, "body", "top", [-1.4 + .7 * i, 0, 0], level=2) for i in range(5)],
    *[P(f"blue_light_{i}", "dome", (.3, .25), "#1f6fe0", "cab", "top", [0, y, 0], level=2) for i, y in enumerate((-.55, .55))],
    P("bumper", "box", (.15, 2, .25), STEEL, "chassis", "right", level=2),
    *[P(f"headlight_{i}", "sphere", (.22,), GLOW, "cab", "right", [0, y, -.4], level=2) for i, y in enumerate((-.7, .7))],
    # 3: what a closer look shows
    *[P(f"rim_{s}_{i}", "cylinder", (.52, .06), STEEL, f"wheel_{s}_{i}", s, points="front", level=3) for s in ("front", "back") for i in range(2)],
    *[P(f"guard_{s}_{i}", "box", (1.05, .12, .07), "#8f1720", "body" if i == 0 else "cab", s, [-.8 if i == 0 else -.15, 0, -.7 if i == 0 else -.74], level=3) for s in ("front", "back") for i in range(2)],
    *[P(f"locker_handle_{i}", "box", (.3, .05, .05), DARK, f"locker_front_{i}", "front", [0, 0, -.27], level=3) for i in range(3)],
    P("door", "box", (.92, .02, 1.42), "#d42b35", "cab", "front", level=3), P("door_handle", "box", (.18, .06, .05), STEEL, "door", "front", [-.3, 0, -.12], level=3),
    *[P(f"mirror_arm_{s}", "box", (.05, .22, .05), DARK, "cab", s, [.6, 0, .5], level=3) for s in ("front", "back")],
    *[P(f"mirror_{s}", "box", (.07, .16, .34), DARK, f"mirror_arm_{s}", s, level=3) for s in ("front", "back")],
    *[P(f"grille_{i}", "box", (.04, .95, .05), DARK, "cab", "right", [0, 0, -.28 - .11 * i], level=3) for i in range(4)],
    *[P(f"rung_more_{i}", "box", (.08, .5, .07), STEEL, "body", "top", [-1.05 + .7 * i, 0, 0], level=3) for i in range(4)],
    P("light_bar", "box", (.24, .7, .12), WHITE, "cab", "top", level=3), P("plate", "box", (.03, .52, .13), WHITE, "bumper", "right", level=3),
    P("hose_reel", "torus", (.52, .16), "#e8d9b0", "body", "left", [0, 0, .1], points="right", level=3), P("reel_hub", "cylinder", (.2, .2), DARK, "body", "left", [0, 0, .1], points="left", level=3),
    # 4: everything
    *[P(f"hub_{s}_{i}", "dome", (.2, .07), "#8d949a", f"rim_{s}_{i}", s, points=s, level=4) for s in ("front", "back") for i in range(2)],
    *[P(f"bolt_{i}_{k}", "cylinder", (.05, .03), "#70777d", f"rim_front_{i}", "front", [x, 0, z], points="front", level=4)
      for i in range(2) for k, (x, z) in enumerate(((0, .18), (.17, .06), (.11, -.15), (-.11, -.15), (-.17, .06)))],
    *[P(f"slat_{i}_{k}", "box", (.81, .02, .02), "#9aa1a6", f"locker_front_{i}", "front", [0, 0, -.13 + .12 * k], level=4) for i in range(3) for k in range(4)],
    *[P(f"wiper_{i}", "box", (.03, .03, .42), DARK, "windscreen", "right", [0, y, -.06], level=4) for i, y in enumerate((-.4, .4))],
    P("cannon_base", "cylinder", (.3, .2), DARK, "body", "top", [1.35, -.68, 0], level=4), P("cannon", "cylinder", (.13, .75), "#c9a227", "cannon_base", "top", [.1, 0, 0], points="right", level=4),
    P("nozzle", "cone", (.2, .22), "#c9a227", "cannon", "right", points="left", level=4),
    P("antenna", "cylinder", (.025, .7), DARK, "cab", "top", [-.55, .75, 0], level=4),
    *[P(f"signal_{i}", "box", (.05, .16, .1), "#f08a1c", "cab", "right", [0, y, -.6], level=4) for i, y in enumerate((-.82, .82))],
    *[P(f"tail_light_{i}", "box", (.04, .16, .26), "#ff4a3d", "body", "left", [0, y, -.45], level=4) for i, y in enumerate((-.8, .8))],
    *[P(f"coupling_{i}", "cylinder", (.15, .12), "#c9a227", "body", "front", [x, 0, -.6], points="front", level=4) for i, x in enumerate((.25, .5, .75))],
    # 112 on the door
    *[P(f"one_{k}", "box", (.045, .015, .26), WHITE, "door", "front", [x, 0, -.36], level=4) for k, x in enumerate((-.17, -.03))],
    *[P(f"two_{k}", "box", (w, .015, h), WHITE, "door", "front", [x, 0, -.36 + z], level=4)
      for k, (w, h, x, z) in enumerate(((.15, .04, .16, .11), (.045, .11, .2125, .055), (.15, .04, .16, 0), (.045, .11, .1075, -.055), (.15, .04, .16, -.11)))]]
Y = "#f2b81e"
T["submarine"] = [
    P("hull", "cylinder", (1, 2.4), Y, points="right"), P("bow", "dome", (1, .5), Y, "hull", "right", points="right"),
    P("stern", "cone", (1, 1), Y, "hull", "left", points="left"), P("tower", "cylinder", (.55, .5), "#d99a10", "hull", "top", [.2, 0, 0]),
    P("hatch", "dome", (.4, .1), DARK, "tower"), P("periscope", "cylinder", (.07, .5), DARK, "tower", "top", [.15, 0, 0]),
    P("eyepiece", "box", (.2, .09, .09), DARK, "periscope", "right", [0, 0, .19]),
    *[P(f"rim_{i}", "torus", (.36, .07), "#b57f0c", "hull", "front", [x, 0, 0], points="front") for i, x in enumerate((-.75, 0, .75))],
    *[P(f"porthole_{i}", "cylinder", (.27, .06), GLASS, "hull", "front", [x, 0, 0], points="front") for i, x in enumerate((-.75, 0, .75))],
    P("fin_top", "box", (.35, .06, .45), "#d99a10", "stern", "top"), P("fin_bottom", "box", (.35, .06, .45), "#d99a10", "stern", "bottom"),
    P("hub", "sphere", (.14,), DARK, "stern", "left"), P("blade_up", "box", (.04, .12, .7), DARK, "hub", "left"), P("blade_side", "box", (.04, .7, .12), DARK, "hub", "left")]
S = "#f1e9d2"
T["sailingship"] = [
    P("hull", "box", (3.4, 1.1, .7), WOOD), P("bow", "cone", (1, 1), WOOD, "hull", "right", points="right"),
    P("stern", "box", (.9, 1.1, .55), "#6e4526", "hull", "top", [-1.25, 0, 0]), P("foredeck", "box", (.6, 1.1, .25), "#6e4526", "hull", "top", [1.35, 0, 0]),
    P("gold_line", "box", (3.4, .03, .08), "#d8a62a", "hull", "front", [0, 0, .25]), P("stern_window", "box", (.5, .03, .22), "#f7d774", "stern", "front"),
    P("mast_main", "cylinder", (.1, 2.9), "#5d3b20", "hull", "top", [-.1, 0, 0]), P("mast_front", "cylinder", (.1, 2.3), "#5d3b20", "hull", "top", [.9, 0, 0]),
    P("sail_main_low", "box", (.05, 1.8, .95), S, "mast_main", "right", [0, 0, -.35]), P("sail_main_high", "box", (.05, 1.3, .7), S, "mast_main", "right", [0, 0, .65]),
    P("sail_front_low", "box", (.05, 1.5, .8), S, "mast_front", "right", [0, 0, -.2]), P("sail_front_high", "box", (.05, 1.1, .55), S, "mast_front", "right", [0, 0, .6]),
    P("bowsprit", "cylinder", (.07, .8), "#5d3b20", "bow", "right", points="right"),
    P("flag", "box", (.55, .03, .34), "#151515", "mast_main", "left", [0, 0, 1.25]), P("skull", "sphere", (.15,), WHITE, "flag", "front"),
    *[P(f"cannon_{i}", "cylinder", (.16, .22), DARK, "hull", "front", [-1.05 + .65 * i, 0, -.03], points="front") for i in range(4)]]
T["igloo"] = [
    P("snow", "cylinder", (3.8, .1), "#e4eef5"), P("igloo", "dome", (2.4, 1.25), WHITE, "snow"),
    P("tunnel", "cylinder", (.95, .8), "#e9f1f6", "igloo", "front", [0, 0, -.17], points="front"),
    P("rim", "torus", (.98, .12), WHITE, "tunnel", "front", points="front"), P("entrance", "cylinder", (.7, .06), "#26364a", "tunnel", "front", points="front"),
    *[P(f"block_{i}", "box", (.34, .24, .2), "#d5e5ef", "snow", "top", [x, y, 0]) for i, (x, y) in enumerate(((1.35, -.75), (1.0, -1.15)))],
    P("block_top", "box", (.34, .24, .2), WHITE, "block_0")]
A, B = "#c8302c", WHITE
T["marketstall"] = [
    P("back", "box", (2.1, .06, 2.1), WOOD, "ground", "top", [0, .5, 0]), P("roof", "box", (2.3, 1.25, .06), B, "back", "front", [0, 0, 1]),
    *[P(f"stripe_{i}", "box", (.46, 1.25, .05), A if i % 2 == 0 else B, "roof", "top", [-.92 + .46 * i, 0, 0]) for i in range(5)],
    *[P(f"fringe_{i}", "box", (.46, .04, .24), A if i % 2 == 0 else B, "roof", "front", [-.92 + .46 * i, 0, 0]) for i in range(5)],
    *[P(f"post_{i}", "cylinder", (.08, 2.02), "#6e4526", "ground", "top", [x, -.68, 0]) for i, x in enumerate((-1.05, 1.05))],
    P("counter", "box", (1.9, .7, .8), "#a8713f", "ground", "top", [0, -.15, 0]),
    *[P(f"crate_{i}", "box", (.52, .5, .12), "#d8b27a", "counter", "top", [-.6 + .6 * i, 0, 0]) for i in range(3)],
    *[P(f"fruit_{i}_{j}", "sphere", (.2,), c, f"crate_{i}", "top", [dx, dy, 0]) for i, c in enumerate(("#d62f2f", "#f08a1c", "#5aa63a"))
      for j, (dx, dy) in enumerate(((-.13, -.1), (.13, -.1), (0, .1)))]]
T["potion"] = [
    P("belly", "sphere", (.5,), "#8a3fd1"), P("neck", "cylinder", (.17, .22), "#c9a6ee", "belly"), P("rim", "torus", (.24, .05), "#e6d5f7", "neck"),
    P("cork", "cylinder", (.14, .13), "#b98a55", "neck"), P("label", "cylinder", (.24, .03), "#f3e3b5", "belly", "front", points="front"),
    P("mark", "sphere", (.09,), "#8a3fd1", "label", "front"),
    *[P(f"bubble_{i}", "sphere", (d,), "#d9b8ff", "belly", "front", [x, 0, z]) for i, (x, z, d) in enumerate(((.14, .1, .06), (-.13, .13, .05), (.16, -.06, .04), (-.15, -.09, .05)))]]
G = "#f0c23c"
T["gift"] = [
    P("box", "box", (1, 1, .75), "#c8303c"), P("lid", "box", (1.1, 1.1, .2), "#a8202c", "box"),
    P("ribbon_front", "box", (.18, .03, .75), G, "box", "front"), P("ribbon_right", "box", (.03, .18, .75), G, "box", "right"),
    P("lid_front", "box", (.18, .03, .2), G, "lid", "front"), P("lid_right", "box", (.03, .18, .2), G, "lid", "right"),
    P("lid_across", "box", (1.12, .18, .03), G, "lid"), P("lid_along", "box", (.18, 1.12, .03), G, "lid"),
    P("loop_left", "torus", (.42, .1), G, "lid", "top", [-.21, 0, 0], points="front"), P("loop_right", "torus", (.42, .1), G, "lid", "top", [.21, 0, 0], points="front"),
    P("knot", "sphere", (.2,), "#d9a51f", "lid", "top", [0, -.02, 0])]
T["trafficlight"] = [
    P("base", "cylinder", (.55, .1), "#55595e"), P("pole", "cylinder", (.12, 2), "#6b7075", "base"), P("housing", "box", (.44, .32, 1.2), DARK, "pole"),
    P("cap", "box", (.5, .38, .06), "#151515", "housing"),
    *[P(f"light_{n}", "cylinder", (.29, .06), c, "housing", "front", [0, 0, z], points="front") for n, c, z in (("red", "#e0281f", .37), ("yellow", "#f5c518", 0), ("green", "#23b04a", -.37))],
    *[P(f"visor_{n}", "box", (.32, .18, .03), "#151515", "housing", "front", [0, 0, z]) for n, z in (("red", .54), ("yellow", .17), ("green", -.2))],
    P("button", "box", (.14, .08, .2), "#f5c518", "pole", "front", [0, 0, -.1])]
T["ghost"] = [
    P("body", "cylinder", (.8, .75), WHITE), P("head", "dome", (.8, .42), WHITE, "body"),
    *[P(f"eye_{n}", "cylinder", (.14, .03), "#141414", "head", "front", [x, 0, -.06], points="front") for n, x in (("left", -.15), ("right", .15))],
    P("mouth", "cylinder", (.18, .03), "#141414", "body", "front", [0, 0, .2], points="front"),
    *[P(f"arm_{n}", "dome", (.26, .32), WHITE, "body", n, [0, 0, .15], points=n) for n in ("left", "right")],
    *[P(f"hem_{i}", "sphere", (.28,), WHITE, "body", "bottom", [x, y, 0]) for i, (x, y) in enumerate(((.25, 0), (.125, .22), (-.125, .22), (-.25, 0), (-.125, -.22), (.125, -.22)))]]
C = "#7fb069"
T["turtle"] = [
    P("belly", "cylinder", (1, .14), "#d9c58a"), P("shell", "dome", (1.04, .46), "#3f7d3a", "belly"),
    *[P(f"plate_{i}", "dome", (.26, .07), "#2c5a2a", "shell", "top", [x, y, 0]) for i, (x, y) in enumerate(((0, 0), (.27, 0), (-.27, 0), (0, .27), (0, -.27)))],
    P("head", "sphere", (.34,), C, "belly", "front", [0, 0, .04]),
    *[P(f"eye_{n}", "sphere", (.06,), "#141414", "head", "front", [x, 0, .06]) for n, x in (("left", -.09), ("right", .09))],
    *[P(f"leg_{i}", "cylinder", (.24, .2), C, "belly", "bottom", [x, y, 0]) for i, (x, y) in enumerate(((-.32, -.28), (.32, -.28), (-.32, .28), (.32, .28)))],
    P("tail", "cone", (.12, .2), C, "belly", "back", points="back")]


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[2:] or T:
        with Blender() as b:
            problems = build(b, T[name])
            b.call({"op": "render", "path": str(out / f"{name}.png"), "size": 400, "view": "iso"}, timeout=120)
        print(f"{name:14s} {len(T[name]):2d} Teile {problems or 'ok'}", flush=True)


if __name__ == "__main__":
    main()
