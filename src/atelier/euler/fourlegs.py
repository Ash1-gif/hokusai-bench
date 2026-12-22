"""Everything that walks on four legs. The animal is data, never code: there is no branch for a certain animal in here.

All lengths are shares of the shoulder height, so a mouse and an elephant use the same rules. KNOWN are example rows; an
animal that is not listed is described by a model with the same fields (SCHEMA). `cuteness` and `young` change any animal
by the same rule: larger head and eyes, shorter snout and legs.
"""

import random

from atelier.euler import motions
from atelier.euler.thing import Thing

NUMBERS = {  # name: (lowest, highest, meaning)
    "height_m": (.05, 6, "real shoulder height in metres"),
    "body_length": (.8, 2.2, "chest to rump, horse 1.1, cat 1.5, dachshund 2.1"),
    "body_thickness": (.2, .8, "height of the trunk, greyhound 0.35, elephant 0.65"),
    "leg_thickness": (.05, .32, "horse 0.09, cat 0.16, elephant 0.27"),
    "neck_length": (0, 1.4, "0 = head sits on the body, horse 0.55, giraffe 1.1"),
    "neck_angle": (0, 85, "degrees, 0 = straight ahead, 85 = upright"),
    "neck_thickness": (.08, .6, "horse 0.25"),
    "head_size": (.2, .8, "width of the skull without snout, horse 0.24, cat 0.55"),
    "snout_length": (0, 1.6, "in head sizes, 0 = flat face, cat 0.15, wolf 0.7, horse 1.2"),
    "snout_width": (.25, 1, "in head sizes, fox 0.35, pig 0.6"),
    "ear_size": (0, 2.2, "in head sizes, cat 0.6, rabbit 1.6, elephant 1.8"),
    "tail_length": (0, 1.3, "pig 0.2, horse 0.7, cat 0.9"),
    "tail_thickness": (.02, .4, "cat 0.1, fox 0.25"),
}
CHOICES = {"ear_shape": ["pointed", "round", "hanging", "long", "fan"], "tail_direction": ["up", "level", "down"],
           "tail_end": ["plain", "tuft", "tip"], "feet": ["paws", "hooves"], "pattern": ["plain", "striped", "spotted", "patched"],
           "horns": ["none", "short", "curved", "antlers", "on the nose"]}
FLAGS = {"mane": "along the neck", "trunk": "like an elephant", "tusks": "", "hump": "like a camel", "light_belly": "", "dark_legs": ""}
COLORS = {"color": "coat", "second_color": "pattern, mane, tail end, dark legs", "face_color": "snout"}
SCHEMA = {"type": "object", "additionalProperties": False, "required": [*NUMBERS, *CHOICES, *FLAGS, *COLORS], "properties": {
    **{k: {"type": "number", "minimum": lo, "maximum": hi} for k, (lo, hi, _) in NUMBERS.items()},
    **{k: {"type": "string", "enum": v} for k, v in CHOICES.items()}, **{k: {"type": "boolean"} for k in FLAGS},
    **{k: {"type": "string", "pattern": "^#[0-9a-f]{6}$"} for k in COLORS}}}
GUIDE = "\n".join([*(f"- {k}: {lo} to {hi}, {text}" for k, (lo, hi, text) in NUMBERS.items()), *(f"- {k}: {', '.join(v)}" for k, v in CHOICES.items()),
                   *(f"- {k}: true or false{', ' + v if v else ''}" for k, v in FLAGS.items()), *(f"- {k}: hex colour, {v}" for k, v in COLORS.items())])


def row(numbers: str, choices: str, colors: str, flags: str = "") -> dict:
    return {**dict(zip(NUMBERS, map(float, numbers.split()))), **dict(zip(CHOICES, choices.split("/"))), **dict(zip(COLORS, colors.split())),
            **{k: k in flags.split() for k in FLAGS}}


#            height length thick leg  neck angle nthick head snout swidth ear tail tthick
KNOWN = {
    "cat": row(".25 1.45 .5 .15 .08 45 .3 .62 .12 .55 .62 .85 .11", "pointed/up/plain/paws/striped/none", "#e8923a #b8611c #f3e3c8"),
    "dog": row(".55 1.25 .48 .13 .25 55 .3 .42 .62 .5 .7 .5 .1", "hanging/up/plain/paws/patched/none", "#c98f52 #7a4a24 #e9d2ad"),
    "horse": row("1.6 1.2 .45 .09 .55 55 .27 .26 1.25 .62 .5 .75 .12", "pointed/down/tuft/hooves/plain/none", "#8a5a34 #3a2417 #5f3d24", "mane"),
    "pig": row(".7 1.5 .68 .15 0 20 .5 .5 .4 .6 .5 .16 .04", "pointed/up/plain/hooves/plain/none", "#eeaaa8 #d98a8a #e08f93"),
    "elephant": row("3 1.25 .66 .25 .08 40 .5 .5 .12 .6 1.5 .5 .05", "fan/down/tuft/hooves/plain/none", "#8f959c #5f656c #8f959c", "trunk tusks"),
}


def make(f: dict, rng: random.Random, cuteness: int = 0, young: bool = False) -> Thing:
    t = Thing()
    main, second, face_color, black = f["color"], f["second_color"], f["face_color"], "#17171a"
    n = {k: min(hi, max(lo, float(f[k]))) for k, (lo, hi, _) in NUMBERS.items()}
    soft = 1 + .13 * cuteness + (.25 if young else 0)
    girth, long = n["body_thickness"], n["body_length"] * (.85 if young else 1)
    leg = max(.12, 1 - girth * .92) * (1 - .10 * cuteness) * (.85 if young else 1)
    hd, snout = n["head_size"] * soft, n["snout_length"] / soft
    lt, wide = n["leg_thickness"], girth * .88
    z = leg + girth * .45
    root = t.joint("root", (0, 0, 0))
    body = t.joint("body", (0, 0, z), root)
    t.part(body, "ball", (wide * 1.04, long * 1.04, girth * 1.03), (0, 0, z), main)
    t.part(body, "ball", (wide, long * .56, girth), (0, -long * .22, z), main)
    t.part(body, "ball", (wide * 1.02, long * .52, girth * .98), (0, long * .24, z), main)
    if f["light_belly"]:
        t.part(body, "ball", (wide * .8, long * .84, girth * .7), (0, -long * .02, z - girth * .17), face_color)
    if f["hump"]:
        t.part(body, "ball", (wide * .6, long * .36, girth * .8), (0, long * .04, z + girth * .45), main)

    foot, lower = black if f["feet"] == "hooves" else second if f["dark_legs"] else main, second if f["dark_legs"] else main
    for s, side in ((-1, "left"), (1, "right")):
        for y, end in ((-1, "front"), (1, "back")):
            hip = (s * max(wide * .30, lt * .55), y * long * .33, z - girth * .10)
            knee, ground = (hip[0], hip[1] + y * .012, leg * .5), (hip[0], hip[1], lt * .42)
            j = t.joint(f"leg_{end}_{side}", hip, body)
            t.limb(j, hip, knee, lt * (1.55 if y > 0 else 1.35), main, end=lt)
            k = t.joint(f"knee_{end}_{side}", knee, j)
            t.limb(k, knee, ground, lt, lower, end=lt * .92)
            if f["feet"] == "hooves":
                t.part(k, "taper", (lt * 1.25, lt * 1.3, lt * .7), (ground[0], ground[1] - lt * .06, lt * .35), foot)
                t.parts[-1]["ratio"] = .85
            else:
                t.part(k, "ball", (lt * 1.25, lt * 1.75, lt * .9), (ground[0], ground[1] - lt * .32, lt * .43), foot)

    # tail: always three joints, whatever its shape
    if n["tail_length"] > .03:
        step, d = n["tail_length"] / 3, {"up": ((.55, .8), (.2, 1), (-.15, 1)), "level": ((.95, .1), (1, -.05), (1, .1)), "down": ((.6, -.6), (.2, -1), (.05, -1))}[f["tail_direction"]]
        p, parent, fat = (0, long * .46, z + girth * .22), body, n["tail_thickness"]
        for i, (dy, dz) in enumerate(d):
            q = (0, p[1] + dy * step, max(fat * .5, p[2] + dz * step))
            parent = t.joint(f"tail_{i + 1}", p, parent)
            t.limb(parent, p, q, fat, second if i == 2 and f["tail_end"] == "tip" else main, end=fat * (.75 if i == 2 else 1))
            p = q
        if f["tail_end"] == "tuft":
            t.part(parent, "ball", (max(.1, fat * 1.6), max(.1, fat * 1.6), max(.24, fat * 2.4)), (p[0], p[1], p[2] - .04), second)

    # neck and head
    import math
    a, base = math.radians(n["neck_angle"]), (0, -long * .40, z + girth * .24)
    reach = n["neck_length"] + hd * .30
    top = (0, base[1] - math.cos(a) * reach, base[2] + math.sin(a) * reach)
    neck = t.joint("neck", base, body)
    t.limb(neck, base, top, max(n["neck_thickness"], .1), main, end=max(.08, min(n["neck_thickness"], hd * .8)))
    head, r = t.joint("head", top, neck), hd / 2
    c = (0, top[1] - r * .35, top[2] + r * .30)

    def on(shape, size, at, color, rot=(0, 0, 0), level=1, joint=head):
        t.part(joint, shape, [v * r for v in size], [q + v * r for q, v in zip(c, at)], color, rot, level)
    on("ball", (1.95, 2.0, 1.8), (0, 0, 0), main)
    sw, sl = f_width(n["snout_width"]), snout * 2
    mouth = (0, -.72 - sl * .5, -.28 - sl * .14)
    on("ball", (sw * 2, sl + 1.0, sw * 1.7), (0, mouth[1] + .12, mouth[2]), face_color)
    tip = mouth[1] - (sl + 1.0) / 2 + .14
    if not f["trunk"]:
        on("ball", (max(.22, sw * .8), .24, max(.18, sw * .55)), (0, tip, mouth[2] + sw * .32), second if f["feet"] == "hooves" else black)
    eye = .34 + .08 * cuteness + (.06 if young else 0)
    for s in (-1, 1):
        x, y = .60, -.70 + .10 * min(sl, 2)
        on("ball", (eye, eye * .8, eye * 1.12), (s * x, y, .18), black)
        on("ball", (eye * .34, eye * .3, eye * .34), (s * (x + .02), y - eye * .36, .18 + eye * .28), "#ffffff", level=2)
    es = n["ear_size"] * 2 * (1 if f["ear_shape"] == "fan" else min(1.0, 1.1 / soft + .1))
    if es > .1:
        for s, side in ((-1, "left"), (1, "right")):
            at = {"fan": (s * .85, .1, .25), "hanging": (s * .82, .05, .55)}.get(f["ear_shape"], (s * .56, .08, .72))
            e = t.joint(f"ear_{side}", [q + v * r for q, v in zip(c, at)], head)
            shape, size, off, rot = {
                "pointed": ("cone", (.62 * es ** .5, .34, es), (s * .1, 0, es * .40), (0, s * 14, 0)),
                "round": ("ball", (es * .8, .26, es * .8), (s * .1, 0, es * .24), (0, 0, 0)),
                "long": ("ball", (.42, .26, es), (s * .08, .05, es * .44), (-8, s * 8, 0)),
                "hanging": ("ball", (.26, .56, es), (s * .16, 0, -es * .36), (0, s * -10, 0)),
                "fan": ("ball", (es * .85, .16, es), (s * es * .36, .15, -es * .06), (0, 0, s * -22))}[f["ear_shape"]]
            on(shape, size, [p + q for p, q in zip(at, off)], main, rot, joint=e)
            if f["ear_shape"] != "hanging":
                on(shape, (size[0] * .62, size[1] * .7, size[2] * .7), [p + q for p, q in zip(at, (off[0], off[1] - .11, off[2] * .92))], face_color, rot, joint=e)
    if f["trunk"]:
        parent, p = head, [q + v * r for q, v in zip(c, (0, tip + .1, mouth[2]))]
        down = max(.2, p[2] - .18)
        for i, (y, share) in enumerate(((-.10, .36), (-.04, .36), (-.13, .22))):
            q = (0, p[1] + y * down, p[2] - share * down)
            parent = t.joint(f"trunk_{i + 1}", p, parent)
            t.limb(parent, p, q, hd * (.42 - .09 * i), main, end=hd * (.33 - .09 * i))
            p = q
    if f["tusks"]:
        for s in (-1, 1):
            on("cone", (.2, .2, 1.1), (s * sw * .9, tip - .1, mouth[2] - .15), "#f4efe0", (72, 0, 0))
    h = f["horns"]
    if h == "on the nose":
        on("cone", (.42, .42, 1.1), (0, tip + .28, mouth[2] + sw * .8 + .42), "#d8d0bd", (12, 0, 0))
        on("cone", (.3, .3, .5), (0, tip + .85, mouth[2] + sw * .8 + .32), "#d8d0bd", (8, 0, 0))
    elif h != "none":
        for s in (-1, 1):
            foot_, col = [q + v * r for q, v in zip(c, (s * .38, .0, .80))], "#d8cbb0" if h != "antlers" else "#8b6b45"
            if h == "short":
                on("cone", (.24, .24, .7), (s * .42, .02, 1.12), col, (0, s * 10, 0))
                continue
            path = [(.35, .1, .55), (.45, .25, .5), (.1, .1, .5)] if h == "curved" else [(.45, .25, .85), (.35, .1, .85)]
            for i, d in enumerate(path):
                q = [foot_[0] + s * d[0] * r, foot_[1] + d[1] * r, foot_[2] + d[2] * r]
                t.limb(head, foot_, q, r * (.2 - .04 * i), col, end=r * (.16 - .04 * i))
                if h == "antlers":
                    t.limb(head, q, (q[0] + s * r * .1, q[1] - r * .5, q[2] + r * .5), r * .13, col, end=r * .07)
                foot_ = q
    if f["mane"]:
        for i in range(6):
            k = i / 5
            at = [b + (e - b) * k for b, e in zip(base, top)]
            back = (0, math.sin(a) * n["neck_thickness"] * .48, math.cos(a) * n["neck_thickness"] * .48)
            t.part(neck, "ball", (n["neck_thickness"] * .42, reach * .3 + .05, reach * .3 + .05), [p + q for p, q in zip(at, back)], second)
        on("ball", (.5, .6, .6), (0, -.25, .92), second)

    # pattern: follows the trunk, whatever its proportions
    if f["pattern"] == "striped":
        for i in range(5):
            y = long * (-.32 + .16 * i)
            k = (1 - (2 * y / (long * 1.12)) ** 2) ** .5
            t.part(body, "ring", (wide * 1.06 * k, .045, girth * 1.04 * k), (0, y, z), second)
    elif f["pattern"] in ("spotted", "patched"):
        count, big = (26, .16) if f["pattern"] == "spotted" else (5, .46)
        for i in range(count):
            y = long * (-.40 + .80 * ((i * .7549) % 1))
            u, k = math.radians(-65 + 230 * ((i * .5698 + .1) % 1) - 25), (1 - (2 * y / (long * 1.1)) ** 2) ** .5
            s = girth * big * rng.uniform(.8, 1.2)
            t.part(body, "ball", (s, s * 1.1, s), (math.cos(u) * wide * .5 * k * (.94 if count > 9 else .72), y, z + math.sin(u) * girth * .5 * k * (.94 if count > 9 else .72)), second)

    m = n["height_m"] * (.55 if young else 1) * rng.uniform(.97, 1.03)
    for q in t.parts:
        q["size"], q["at"] = [round(v * m, 5) for v in q["size"]], [round(v * m, 5) for v in q["at"]]
    for q in t.joints.values():
        q["at"] = [round(v * m, 5) for v in q["at"]]
    pace = .55 + .35 * min(2.0, n["height_m"]) ** .5  # large animals step more slowly
    t.motions = {"idle": motions.fit(motions.idle(), t), "walk": motions.fit(motions.walk(round(pace, 2)), t)}
    return t


def f_width(share: float) -> float:
    return .25 + .75 * share
