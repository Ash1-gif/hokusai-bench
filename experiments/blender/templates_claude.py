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

OAK, IRON = "#9a6435", "#4b5157"
T["barrel"] = [
    P("belly", "cylinder", (.8, .5), OAK), P("top", "cylinder", (.7, .25), OAK, "belly"), P("bottom", "cylinder", (.7, .25), OAK, "belly", "bottom"),
    P("hoop_top", "cylinder", (.84, .06), IRON, "belly", "top", level=2), P("hoop_low", "cylinder", (.84, .06), IRON, "belly", "bottom", level=2),
    P("lid", "cylinder", (.6, .03), "#7b4c25", "top", level=2), P("tap", "cylinder", (.07, .16), "#c9a227", "bottom", "front", points="front", level=2),
    *[P(f"stave_{i}", "box", (.012, .02, .46), "#6e4322", "belly", "front", [x, 0, 0], level=3) for i, x in enumerate((-.27, -.16, -.05, .06, .17, .28))],
    P("tap_handle", "box", (.12, .03, .03), "#c9a227", "tap", "top", level=3), P("cork", "cylinder", (.09, .05), "#c79a63", "lid", "top", [.14, 0, 0], level=3),
    *[P(f"plank_{i}", "box", (.012, .5, .01), "#5b3819", "lid", "top", [x, 0, 0], level=4) for i, x in enumerate((-.15, -.05, .05))],
    *[P(f"rivet_{i}", "sphere", (.035,), "#8b9298", "belly", "front", [x, 0, -.22], level=4) for i, x in enumerate((-.25, 0, .25))]]
T["campfire"] = [
    P("ash", "cylinder", (1.0, .05), "#4a4644"),
    *[P(f"stone_{i}", "sphere", (.26,), c, "ground", "top", [x, y, 0]) for i, (x, y, c) in enumerate(((.55, 0, "#8d8f92"), (.39, .39, "#77797c"), (0, .55, "#8d8f92"), (-.39, .39, "#6d6f72"), (-.55, 0, "#8d8f92"), (-.39, -.39, "#77797c"), (0, -.55, "#6d6f72"), (.39, -.39, "#8d8f92")))],
    P("log_1", "cylinder", (.13, .8), "#6b4423", "ash", "top", [0, -.1, 0], points="right"), P("log_2", "cylinder", (.13, .8), "#7d5230", "log_1", "top", points="front"),
    P("flame", "cone", (.42, .75), "#f0641e", "log_2"), P("flame_left", "cone", (.24, .42), "#f58a1f", "ash", "top", [-.2, .16, 0]), P("flame_right", "cone", (.24, .46), "#f58a1f", "ash", "top", [.22, .14, 0]),
    P("flame_front", "cone", (.26, .5), "#ffc62b", "ash", "top", [.03, -.22, 0], level=2), P("log_3", "cylinder", (.12, .7), "#5b3819", "ash", "top", [0, .22, 0], points="right", level=2),
    *[P(f"log_end_{i}", "cylinder", (.1, .02), "#d9ae76", f"log_{n}", d, points=d, level=2) for i, (n, d) in enumerate(((1, "right"), (1, "left"), (2, "front")))],
    *[P(f"ember_{i}", "sphere", (.07,), "#ff7a2a", "ash", "top", [x, y, 0], level=3) for i, (x, y) in enumerate(((.3, -.2), (-.3, -.18), (-.14, .3), (.34, .02)))],
    *[P(f"pebble_{i}", "sphere", (.1,), "#9a9c9f", "ground", "top", [x, y, 0], level=4) for i, (x, y) in enumerate(((.62, -.24), (-.22, -.64), (-.64, .22), (.24, .64)))]]
T["mushroom"] = [
    P("stem", "cylinder", (.3, .5), "#f1e6d0"), P("cap", "dome", (.95, .42), "#cf2b2b", "stem"),
    P("gills", "cylinder", (.86, .04), "#e7d6b5", "stem", "top", [0, 0, -.02], level=2),
    *[P(f"dot_{i}", "dome", (d, .04), WHITE, "cap", "top", [x, y, 0], level=2) for i, (x, y, d) in enumerate(((0, 0, .2), (.24, -.1, .15), (-.22, -.14, .16), (.05, -.29, .13), (-.1, .26, .15), (.2, .22, .12)))],
    P("collar", "cylinder", (.36, .03), "#dcc9a4", "gills", "bottom", level=3),
    P("soil", "cylinder", (.8, .05), "#5b3d25", "stem", "bottom", level=3),
    *[P(f"grass_{i}", "cone", (.05, .2), "#5aa63a", "soil", "top", [x, y, 0], level=3) for i, (x, y) in enumerate(((.26, -.12), (.3, .06), (-.27, -.1), (-.24, .14), (.05, -.3)))],
    P("small_stem", "cylinder", (.1, .16), "#f1e6d0", "soil", "top", [-.2, -.2, 0], level=4), P("small_cap", "dome", (.26, .13), "#cf2b2b", "small_stem", level=4)]
T["crystal"] = [
    P("rock", "dome", (1.2, .22), "#5a5d66"), P("main", "cylinder", (.32, .8), "#8a4fe0", "rock"), P("main_tip", "cone", (.32, .34), "#a878f0", "main"),
    P("left", "cylinder", (.22, .42), "#7a3fd0", "rock", "top", [-.3, .02, 0]), P("left_tip", "cone", (.22, .24), "#a878f0", "left"),
    P("right", "cylinder", (.24, .55), "#9a63ea", "rock", "top", [.3, .05, 0]), P("right_tip", "cone", (.24, .26), "#bd97f7", "right"),
    P("front", "cylinder", (.17, .26), "#9a63ea", "rock", "top", [.1, -.32, 0], level=2), P("front_tip", "cone", (.17, .19), "#cdb0fb", "front", level=2),
    P("back", "cylinder", (.2, .5), "#6b34bd", "rock", "top", [-.08, .32, 0], level=2), P("back_tip", "cone", (.2, .22), "#8a4fe0", "back", level=2),
    *[P(f"shard_{i}", "cone", (.09, h), "#cdb0fb", "rock", "top", [x, y, 0], level=3) for i, (x, y, h) in enumerate(((-.2, -.3, .2), (.4, -.2, .22), (-.44, -.14, .16), (.42, .24, .18)))],
    *[P(f"stone_{i}", "sphere", (d,), "#6e727c", "ground", "top", [x, y, 0], level=4) for i, (x, y, d) in enumerate(((.62, -.2, .14), (-.56, -.32, .17), (.1, -.64, .1), (-.62, .22, .12)))]]
B1, B2 = "#8fa3b0", "#4d6170"
T["robot"] = [
    P("torso", "box", (.6, .4, .6), B1), P("head", "box", (.48, .38, .36), "#b7c6cf", "torso"),
    *[P(f"arm_{n}", "cylinder", (.13, .5), B2, "torso", n, [0, 0, -.02]) for n in ("left", "right")], *[P(f"leg_{i}", "cylinder", (.16, .36), B2, "torso", "bottom", [x, 0, 0]) for i, x in enumerate((-.16, .16))],
    *[P(f"foot_{i}", "box", (.24, .36, .1), B1, f"leg_{i}", "bottom", [0, -.04, 0]) for i in range(2)],
    *[P(f"eye_{i}", "cylinder", (.13, .05), "#35e0d0", "head", "front", [x, 0, .04], points="front", level=2) for i, x in enumerate((-.11, .11))],
    P("mouth", "box", (.22, .03, .05), B2, "head", "front", [0, 0, -.1], level=2), P("antenna", "cylinder", (.03, .18), B2, "head", level=2), P("bulb", "sphere", (.09,), "#ff5a4a", "antenna", level=2),
    P("panel", "box", (.38, .03, .28), "#dfe7eb", "torso", "front", [0, 0, .06], level=2), *[P(f"hand_{n}", "sphere", (.17,), B1, f"arm_{n}", "bottom", level=2) for n in ("left", "right")],
    *[P(f"button_{i}", "cylinder", (.06, .03), c, "panel", "front", [x, 0, -.06], points="front", level=3) for i, (x, c) in enumerate(((-.11, "#ff5a4a"), (0, "#ffc62b"), (.11, "#4cc46a")))],
    P("gauge", "box", (.28, .02, .07), "#23323c", "panel", "front", [0, 0, .06], level=3), *[P(f"ear_{n}", "cylinder", (.15, .06), B2, "head", n, points=n, level=3) for n in ("left", "right")],
    P("neck", "torus", (.3, .05), B2, "torso", level=3), P("backpack", "box", (.36, .14, .4), B2, "torso", "back", level=3),
    *[P(f"bar_{i}", "box", (.03, .015, .04), "#35e0d0", "gauge", "front", [-.1 + .05 * i, 0, 0], level=4) for i in range(4)],
    *[P(f"screw_{i}", "sphere", (.035,), "#dfe7eb", "torso", "front", [x, 0, z], level=4) for i, (x, z) in enumerate(((-.25, .25), (.25, .25), (-.25, -.25), (.25, -.25)))],
    *[P(f"tooth_{i}", "box", (.02, .01, .05), "#dfe7eb", "mouth", "front", [-.06 + .06 * i, 0, 0], level=4) for i in range(3)]]
T["pickaxe"] = [
    P("handle", "cylinder", (.07, 1.1), OAK), P("head", "box", (.18, .13, .13), IRON, "handle"),
    *[P(f"arm_{n}", "cylinder", (.1, .22), "#7b848b", "head", n, points=n) for n in ("left", "right")], *[P(f"tip_{n}", "cone", (.1, .3), "#a9b2b8", f"arm_{n}", n, points=n) for n in ("left", "right")],
    P("grip", "cylinder", (.085, .26), "#5b3819", "handle", "bottom", level=2), P("knob", "sphere", (.12,), OAK, "grip", "bottom", level=2),
    P("wedge", "box", (.05, .05, .04), "#d9ae76", "head", level=3), P("rivet", "sphere", (.05,), "#c9ced3", "head", "front", level=3), *[P(f"band_{n}", "cylinder", (.12, .04), IRON, f"arm_{n}", n, points=n, level=3) for n in ("left", "right")]]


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
