"""The cat: one plan, 5 breeds x 3 poses x 6 coats x 4 patterns x 2 ages x 3 levels of cuteness."""

import random

from . import Thing, motions

FIELDS = {
    "pose": ["standing", "sitting", "lying"], "breed": ["house cat", "siamese", "persian", "sphynx", "maine coon"],
    "coat": ["orange", "black", "white", "grey", "brown", "cream"], "pattern": ["plain", "striped", "patched", "white socks"],
    "age": ["adult", "kitten"], "cuteness": ["normal", "cute", "very cute"]}
COATS = {"orange": ("#e8923a", "#b8611c"), "black": ("#34343a", "#1d1d21"), "white": ("#f2efe8", "#cfc8bb"), "grey": ("#8d949c", "#5f666e"),
         "brown": ("#8a5f3c", "#573821"), "cream": ("#ecd3a6", "#c9a267")}
EYES = ["#7fc04a", "#e0b02c", "#4aa3d8"]


def make(f: dict, rng: random.Random) -> Thing:
    t = Thing()
    main, dark = COATS[f["coat"]]
    white, pink, black = "#f8f5ee", "#e79aa0", "#17171a"
    breed, kitten, cute = f["breed"], f["age"] == "kitten", FIELDS["cuteness"].index(f["cuteness"])
    eye = "#4aa3d8" if breed == "siamese" else rng.choice(EYES)
    slim = {"siamese": .86, "sphynx": .84, "persian": 1.2, "maine coon": 1.12}.get(breed, 1.0)
    if breed == "sphynx":
        main, dark = "#e6bfa8", "#c99782"
    size = (.62 if kitten else 1.0) * (1.15 if breed == "maine coon" else 1.0) * rng.uniform(.96, 1.04)
    head = .205 * (1.22 if kitten else 1.0) * (1 + .15 * cute) * (1.06 if breed == "persian" else 1.0)
    leg = .15 * (.82 if kitten else 1.0) * (1 - .12 * cute) * (.8 if breed == "persian" else 1.08 if breed in ("siamese", "sphynx") else 1.0)
    w, h, long = .185 * slim, .19 * slim, .40 * (.86 if kitten else 1.0) * (1 - .06 * cute)
    paw = white if f["pattern"] == "white socks" else dark if breed == "siamese" else main
    tip = dark if breed == "siamese" else main
    thick = .062 * slim
    root = t.joint("root", (0, 0, 0))
    pose = f["pose"]

    # trunk and legs. (hip, shoulder): where the legs and the neck start
    if pose == "sitting":
        body = t.joint("body", (0, .08, .1), root)
        t.part(body, "ball", (w * 1.28, w * 1.35, h * 1.2), (0, .08, h * .62), main)
        t.part(body, "ball", (w * 1.02, w * 1.0, long * .8), (0, .0, h * .62 + long * .28), main, (-20, 0, 0))
        neck = (0, -.055, h * .62 + long * .60)
        for s, side in ((-1, "left"), (1, "right")):
            a, b = (s * w * .30, -.05, long * .52), (s * w * .30, -.095, thick * .4)
            j = t.joint(f"leg_front_{side}", a, body)
            t.limb(j, a, b, thick * 1.05, main, end=thick * .95)
            t.part(j, "ball", (thick * 1.25, thick * 1.7, thick * .95), (b[0], b[1] - thick * .3, thick * .45), paw)
            t.part(body, "ball", (w * .5, w * .95, h * .85), (s * w * .52, .06, h * .42), main)
            t.part(body, "ball", (thick * 1.3, thick * 2.2, thick * .95), (s * w * .58, -.055, thick * .45), paw)
        tail = [(0, .08 + w * .62, .05), (.10 * slim, .10 + w * .85, .035), (.19 * slim, .04 + w * .5, .032), (.21 * slim, -.06, .03)]
        chest = (0, -.055, long * .56)
    else:
        lying = pose == "lying"
        z = h * .52 if lying else leg + h * .42
        body = t.joint("body", (0, 0, z), root)
        t.part(body, "ball", (w, long * 1.02, h), (0, 0, z), main)
        t.part(body, "ball", (w * 1.06, long * .52, h * 1.06), (0, long * .24, z), main)
        t.part(body, "ball", (w * 1.0, long * .5, h * 1.08), (0, -long * .24, z + .004), main)
        neck = (0, -long * .47, z + h * .42)
        for x, side in ((-1, "left"), (1, "right")):
            for y, end in ((-1, "front"), (1, "back")):
                a = (x * w * .30, y * long * .30, z - h * .12)
                j = t.joint(f"leg_{end}_{side}", a, body)
                if lying:
                    b = (x * w * .36, y * long * .30 - (.13 if y < 0 else .02), thick * .5)
                    a = (a[0], a[1], thick * .9)
                else:
                    b = (a[0], a[1], thick * .5)
                t.limb(j, a, b, thick * (1.3 if y > 0 else 1.1), main, end=thick)
                t.part(j, "ball", (thick * 1.25, thick * 1.7, thick * .95), (b[0], b[1] - thick * .3, thick * .45), paw)
        back = long * .47
        tail = ([(0, back, z), (.07, back + .09, .05), (.17, back + .06, .035), (.23, back - .05, .032)] if lying else
                [(0, back, z + h * .2), (0, back + .09, z + h * .42), (0, back + .125, z + h * .95), (0, back + .10, z + h * 1.45)])
        chest = (0, -long * .42, z - h * .12)

    # tail: three joints, so that it swings like a chain
    fat = thick * {"persian": 1.5, "maine coon": 1.6, "sphynx": .6, "siamese": .7}.get(breed, .85)
    parent = body
    for i in range(3):
        parent = t.joint(f"tail_{i + 1}", tail[i], parent)
        t.limb(parent, tail[i], tail[i + 1], fat, tip if i == 2 or f["pattern"] == "plain" else dark if f["pattern"] == "striped" and i == 1 else main,
               end=fat * (.8 if i == 2 else 1))

    # head: everything is measured from its own size, so cuter means bigger as a whole
    c = (neck[0], neck[1] - head * .22, neck[2] + head * .30)
    j = t.joint("head", neck, body)
    r = head / 2

    def face(shape, sz, at, color, rot=(0, 0, 0), level=1, joint=j):
        t.part(joint, shape, [v * r for v in sz], [q + v * r for q, v in zip(c, at)], color, rot, level)
    face("ball", (2.05, 1.86, 1.78), (0, 0, 0), main)
    for s in (-1, 1):
        face("ball", (.95, .8, .8), (s * .52, -.42, -.34), main)  # cheeks
    muzzle = dark if breed == "siamese" else white if f["pattern"] in ("white socks", "patched") else main
    push = .82 if breed == "persian" else .92
    for s in (-1, 1):
        face("ball", (.46, .42, .36), (s * .17, -push, -.32), muzzle)
    face("ball", (.2, .16, .14), (0, -push - .19, -.17), pink)
    big = .40 + .07 * cute + (.05 if kitten else 0)
    for s in (-1, 1):
        face("ball", (big, .3, big * 1.12), (s * .43, -.76, .08), eye)
        face("ball", (big * .56, .2, big * .86), (s * .42, -.88, .08), black)
        face("ball", (.12, .1, .12), (s * .42 + .07, -.965, .08 + big * .22), "#ffffff", level=2)
    tall = {"sphynx": 1.25, "siamese": 1.1, "persian": .55}.get(breed, .85)
    for s, side in ((-1, "left"), (1, "right")):
        at = [q + v * r for q, v in zip(c, (s * .56, .02, .66))]
        e = t.joint(f"ear_{side}", at, j)
        lean = s * 16
        face("cone", (.72, .40, tall), (s * (.60 + .06 * tall), .02, .62 + tall * .42), tip, (0, lean, 0), joint=e)
        face("cone", (.44, .22, tall * .72), (s * (.60 + .06 * tall), -.12, .60 + tall * .38), pink, (0, lean, 0), joint=e)
        if breed == "maine coon":
            face("cone", (.12, .10, .42), (s * (.62 + .14 * tall), .02, .62 + tall * .95), dark, (0, lean, 0), joint=e)
        for k, dz in enumerate((-.05, .06)):
            face("rod", (.028, .028, .9), (s * .72, -push + .02, -.30 + dz), "#e9e6df" if f["coat"] == "black" else "#6b6660",
                 (0, 90 + s * (6 - 12 * k), s * 14), 3)

    # coat
    if breed in ("persian", "maine coon"):
        t.part(body, "ball", (w * .98, w * .72, h * .95), (chest[0], chest[1], chest[2] + .02), white if f["coat"] != "white" else "#e6dfd2")
    if f["pattern"] == "striped":
        for x in (-.32, 0, .32):
            face("box", (.12, .5, .1), (x, -.34, .80 - abs(x) * .35), dark, (24, x * 50, 0), 2)
        if pose != "sitting":
            z = t.joints["body"]["at"][2]
            for i in range(4):
                t.part(body, "ring", (w * 1.10, .035, h * 1.12), (0, long * (-.27 + .18 * i), z), dark, level=1)
        else:
            for i in range(3):
                t.part(body, "ring", (w * (1.02 + .1 * i), .03, w * (1.04 + .1 * i)), (0, .0 + .03 * i, h * .62 + long * (.42 - .15 * i)), dark, (70, 0, 0))
    if f["pattern"] == "patched":
        face("ball", (1.0, .9, .9), (.56, -.1, .42), dark)
        z, y = (t.joints["body"]["at"][2], long * .16) if pose != "sitting" else (h * .8, .10)
        t.part(body, "ball", (w * .72, long * .42, h * .7), (-w * .22, y, z + h * .22), dark)
    if f["pattern"] in ("white socks", "patched"):
        t.part(body, "ball", (w * .74, w * .5, h * .9), chest, white)

    for q in t.parts:  # one factor at the end keeps all proportions
        q["size"], q["at"] = [round(v * size, 4) for v in q["size"]], [round(v * size, 4) for v in q["at"]]
    for q in t.joints.values():
        q["at"] = [round(v * size, 4) for v in q["at"]]
    t.motions["idle"] = motions.fit(motions.idle(), t)
    if pose == "standing":
        t.motions["walk"] = motions.fit(motions.walk(.7 if kitten else .9), t)
    return t
