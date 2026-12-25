"""Scene-graph graders for the Blender experiment. Input: list of objects from worker.scene_graph().
Every rule is checked from bounding boxes and colours, no image judging. Score 0-100 plus notes."""

from __future__ import annotations

from typing import Any

Obj = dict[str, Any]


def _touch(a: Obj, b: Obj, tol: float = 0.03) -> bool:
    return all(a["bbox_min"][i] - tol <= b["bbox_max"][i] and b["bbox_min"][i] - tol <= a["bbox_max"][i]
               for i in range(3))


def _grounded(o: Obj, objs: list[Obj], tol: float = 0.03) -> bool:
    return o["bbox_min"][2] <= tol or any(p is not o and _touch(o, p, tol) for p in objs)


def _floating(objs: list[Obj]) -> list[str]:
    """Objects not connected to the ground through a chain of touching objects."""
    on = {id(o) for o in objs if o["bbox_min"][2] <= 0.03}
    changed = True
    while changed:
        changed = False
        for o in objs:
            if id(o) not in on and any(id(p) in on and _touch(o, p) for p in objs if p is not o):
                on.add(id(o))
                changed = True
    return [o["name"] for o in objs if id(o) not in on]


def _hue(rgb: list[float] | None) -> str:
    if not rgb:
        return "none"
    r, g, b = rgb
    mx, mn = max(rgb), min(rgb)
    if mx < 0.12:
        return "black"
    if mn > 0.75 or (mn > 0.6 and mx - mn < 0.2):  # cream is white, not yellow
        return "white"
    if mx - mn < 0.08:
        return "grey"
    if r >= g >= b and r > 0.5 and g > 0.18 and (g - b) > 0.08 and r - g > 0.12:
        return "orange" if g < r * 0.75 else "yellow"
    if r > g and r > b:
        return "red" if g < 0.35 * r else ("orange" if g < 0.75 * r else "yellow")
    if g > r and g > b:
        return "green"
    if b > r and b > g:
        return "blue"
    return "other"


def _roundish(o: Obj) -> bool:
    s = o["size"]
    kind = str(o["kind"]).lower()
    if kind in ("sphere", "uv_sphere", "icosphere", "metaball"):
        return True
    if kind in ("cube", "cylinder", "cone", "torus", "plane"):
        return False
    # Unknown mesh (raw bpy): round enough and many vertices.
    return min(s) > 0 and max(s) / min(s) < 1.35 and (o["verts"] or 0) > 40


def snowman(objs: list[Obj]) -> tuple[float, list[str]]:
    notes: list[str] = []
    pts = 0.0
    balls = sorted([o for o in objs if _roundish(o) and max(o["size"]) > 0.15], key=lambda o: o["center"][2])
    # Stack: balls on one vertical axis, each higher than the one below. Touching is scored on its own,
    # so one gap does not also cost the eyes and the nose.
    stack: list[Obj] = []
    for b in balls:
        if not stack:
            stack = [b]
            continue
        lo = stack[-1]
        centred = abs(b["center"][0] - lo["center"][0]) < 0.3 * max(lo["size"]) and \
            abs(b["center"][1] - lo["center"][1]) < 0.3 * max(lo["size"])
        if b["center"][2] > lo["center"][2] and centred:
            stack.append(b)
    n = len(stack)
    pts += {0: 0, 1: 5, 2: 10}.get(n, 15)
    if n < 3:
        notes.append(f"nur {n} Kugeln übereinander")
    if any(max(o["size"]) > 1.35 * min(o["size"]) for o in stack):  # stretched to an egg
        pts -= 10 if n >= 3 else 0
        notes.append("Kugeln sind verzerrt")
    gaps = [f"{stack[i + 1]['name']}" for i in range(n - 1) if not _touch(stack[i], stack[i + 1], 0.03)]
    if n >= 2 and not gaps:
        pts += 20
    elif gaps:
        notes.append("Lücke unter " + ", ".join(gaps))
    if n >= 2:
        sizes = [max(o["size"]) for o in stack]
        if all(sizes[i] > sizes[i + 1] * 1.05 for i in range(len(sizes) - 1)):
            pts += 5
        else:
            notes.append("Kugeln werden nach oben nicht kleiner")
        whites = sum(_hue(o["color"]) in ("white", "grey") for o in stack)
        pts += 5 * whites / n
        if whites < n:
            notes.append("Körper nicht weiß")
    if stack and stack[0]["bbox_min"][2] <= 0.05:
        pts += 5
    elif stack:
        notes.append("unterste Kugel steht nicht auf dem Boden")
    head = stack[-1] if n >= 2 else None
    if head:
        hr = max(head["size"]) / 2
        small = [o for o in objs if o not in stack and max(o["size"]) < hr * 1.3 and _touch(o, head, 0.04)]
        front = [o for o in small if o["center"][1] < head["center"][1]]
        eyes = [o for o in front if _hue(o["color"]) in ("black", "grey") and o["center"][2] > head["center"][2]]
        pair = any(abs(a["center"][2] - b["center"][2]) < hr * 0.25 and abs(a["center"][0] + b["center"][0] - 2 * head["center"][0]) < hr * 0.25
                   and abs(a["center"][0] - b["center"][0]) > hr * 0.2 for i, a in enumerate(eyes) for b in eyes[i + 1:])
        if pair:
            pts += 15
        else:
            notes.append("kein Augenpaar vorn oben am Kopf")
        # A carrot may be long: judge how thin it is, not its length. (A scarf is wide in two directions.)
        noses = [o for o in objs if o not in stack and sorted(o["size"])[1] < hr and max(o["size"]) < hr * 4
                 and o["center"][1] < head["center"][1] and _touch(o, head, 0.04)
                 and _hue(o["color"]) in ("orange", "red", "yellow")]
        if noses:
            pts += 10
            nose = noses[0]
            # Points forward: longer in y than in x and z, tip beyond the head's front.
            if nose["size"][1] >= max(nose["size"][0], nose["size"][2]) * 1.2 and nose["bbox_min"][1] < head["bbox_min"][1]:
                pts += 5
            else:
                notes.append("Nase zeigt nicht nach vorn")
        else:
            notes.append("keine orange Nase vorn am Kopf")
    flo = _floating(objs)
    if not flo:
        pts += 10
    else:
        notes.append("schwebt: " + ", ".join(flo[:4]))
    extras = [o for o in objs if o not in stack and max(o["size"]) >= 0.05]
    if len(extras) >= 4:  # eyes, nose and at least one more detail (buttons, arms, hat, scarf)
        pts += 10
    else:
        notes.append("kaum Details (Knöpfe, Arme, Hut, Schal)")
    return round(min(100.0, pts), 1), notes


def chest(objs: list[Obj]) -> tuple[float, list[str]]:
    notes: list[str] = []
    pts = 0.0
    boxes = sorted([o for o in objs if max(o["size"]) > 0.3], key=lambda o: -o["size"][0] * o["size"][1] * o["size"][2])
    if not boxes:
        return 0.0, ["keine Truhe gefunden"]
    # A lid that stands open has a larger bounding box than the body, so size alone picks the wrong one.
    ground = [o for o in boxes if o["bbox_min"][2] <= 0.05]
    body = next((o for o in ground if (o["verts"] or 0) > 8), (ground or boxes)[0])
    bx, by, bz = body["size"]
    if bx >= bz * 1.1 and bx >= by:
        pts += 15
    else:
        notes.append("Körper nicht breiter als hoch")
    if body["bbox_min"][2] <= 0.05:
        pts += 5
    else:
        notes.append("Körper steht nicht auf dem Boden")
    if (body["verts"] or 0) > 8:
        pts += 15  # more than a plain box: hollowed (boolean) or modelled
    else:
        notes.append("Körper ist ein einfacher Quader (nicht ausgehöhlt)")
    if _hue(body["color"]) in ("orange", "red", "yellow", "other") and max(body["color"] or [0]) < 0.8:
        pts += 10
    else:
        notes.append("Körper nicht holzfarben (braun)")
    # Lid: touches the top edge of the body; open = taller than it is deep or reaching behind the body.
    lids = [o for o in boxes if o is not body and o["bbox_max"][2] > body["bbox_max"][2] and _touch(o, body, 0.06)
            and o["size"][0] > bx * 0.7]
    if lids:
        pts += 15
        lid = lids[0]
        open_ = lid["size"][2] > min(lid["size"][1], by) * 0.6 or lid["center"][1] > body["bbox_max"][1] - by * 0.2
        if open_:
            pts += 15
        else:
            notes.append("Deckel liegt flach auf (nicht offen)")
    else:
        notes.append("kein Deckel auf der Truhe")
    locks = [o for o in objs if max(o["size"]) < bx * 0.3 and _hue(o["color"]) in ("yellow", "orange")
             and o["center"][1] <= body["bbox_min"][1] + 0.05 and _touch(o, body, 0.04)]
    if locks:
        pts += 15
    else:
        notes.append("kein goldenes Schloss vorn")
    flo = _floating(objs)
    if not flo:
        pts += 10
    else:
        notes.append("schwebt: " + ", ".join(flo[:4]))
    return round(min(100.0, pts), 1), notes


def _groups(objs: list[Obj]) -> list[list[Obj]]:
    """Connected components: objects that touch each other, directly or through others."""
    left, out = list(objs), []
    while left:
        group = [left.pop()]
        for o in group:  # grows while we walk it
            near = [p for p in left if _touch(o, p)]
            group += near
            left = [p for p in left if not any(p is n for n in near)]
        out.append(group)
    return out


def _bounds(objs: list[Obj]) -> tuple[list[float], list[float]]:
    return ([min(o["bbox_min"][i] for o in objs) for i in range(3)],
            [max(o["bbox_max"][i] for o in objs) for i in range(3)])


def table(objs: list[Obj]) -> tuple[float, list[str]]:
    """Table with four chairs, one on each side, all standing apart."""
    notes: list[str] = []
    pts = 0.0
    sets = [g for g in _groups(objs) if _bounds(g)[0][2] <= 0.05 and len(g) >= 2]
    if not sets:
        return 0.0, ["kein Möbel aus mehreren Teilen steht auf dem Boden"]

    def slab(group: list[Obj]) -> Obj:  # widest flat part: table top or seat
        return max(group, key=lambda o: o["size"][0] * o["size"][1])

    sets.sort(key=lambda g: -slab(g)["size"][0] * slab(g)["size"][1])
    desk, chairs = sets[0], sets[1:]
    pts += 5 * min(len(chairs), 4)
    if len(chairs) != 4:
        notes.append(f"{len(chairs)} frei stehende Stühle statt 4")
    top = slab(desk)
    if 0.6 <= top["bbox_max"][2] <= 0.95:
        pts += 10
    else:
        notes.append(f"Tischhöhe {top['bbox_max'][2]:.2f} m")
    legs = [o for o in desk if o is not top and o["bbox_min"][2] <= 0.05 and o["size"][2] > 2 * max(o["size"][:2])]
    if len(legs) >= 4:
        pts += 15
    else:
        notes.append(f"Tisch mit {len(legs)} Beinen")
    sides, backs, seats = set(), 0, 0
    for c in chairs[:4]:
        lo, hi = _bounds(c)
        mid = [(lo[i] + hi[i]) / 2 for i in range(2)]
        d = [mid[i] - top["center"][i] for i in range(2)]
        # Side of the table, relative to its shape, so a long table works too.
        axis = 0 if abs(d[0]) / top["size"][0] > abs(d[1]) / top["size"][1] else 1
        sign = 1 if d[axis] > 0 else -1
        sides.add((axis, sign))
        seat = slab(c)
        if 0.3 <= seat["bbox_max"][2] <= 0.6 and seat["bbox_max"][2] < top["bbox_max"][2]:
            seats += 1
        # Backrest: rises well above the seat, on the side away from the table.
        if any(o is not seat and o["bbox_max"][2] > seat["bbox_max"][2] + 0.2
               and (o["center"][axis] - seat["center"][axis]) * sign > 0.2 * seat["size"][axis] for o in c):
            backs += 1
    pts += 5 * len(sides)
    if len(sides) < 4:
        notes.append(f"Stühle an {len(sides)} von 4 Seiten")
    pts += 3.75 * backs + 2.5 * seats
    if backs < 4:
        notes.append(f"{backs} Lehnen auf der Außenseite")
    if seats < 4:
        notes.append(f"{seats} Sitze in passender Höhe")
    flo = _floating(objs)
    if not flo:
        pts += 10
    else:
        notes.append("schwebt: " + ", ".join(flo[:4]))
    return round(min(100.0, pts), 1), notes


def lighthouse(objs: list[Obj]) -> tuple[float, list[str]]:
    """Round tower with red and white rings, gallery, yellow lamp, roof, door in front."""
    notes: list[str] = []
    pts = 0.0
    rings = [o for o in objs if _hue(o["color"]) in ("red", "white", "grey") and str(o["kind"]).lower() != "plane"]
    if not rings:
        return 0.0, ["kein rot-weißer Turm gefunden"]
    base = max(rings, key=lambda o: o["size"][0] * o["size"][1] * o["size"][2])
    ax, ay = base["center"][:2]
    width = max(base["size"][:2])

    def centred(o: Obj) -> bool:
        return abs(o["center"][0] - ax) < 0.15 * width and abs(o["center"][1] - ay) < 0.15 * width

    lamps = [o for o in objs if centred(o) and _hue(o["color"]) in ("yellow", "orange")]
    lamp = max(lamps, key=lambda o: o["center"][2]) if lamps else None
    # Tower: the rings below the lamp that are not flat discs.
    tower = sorted([o for o in rings if centred(o) and o["size"][2] > 0.2 * max(o["size"][:2])
                    and (lamp is None or o["center"][2] < lamp["center"][2])], key=lambda o: o["center"][2])
    colours = ["red" if _hue(o["color"]) == "red" else "white" for o in tower]
    changes = sum(a != b for a, b in zip(colours, colours[1:]))
    pts += 25 * min(changes, 3) / 3
    if changes < 3:
        notes.append(f"{changes} Farbwechsel rot/weiß statt mindestens 3")
    if tower:
        lo, hi = _bounds(tower)
        if hi[2] - lo[2] >= 2.9 * max(hi[0] - lo[0], hi[1] - lo[1]):
            pts += 10
        else:
            notes.append("Turm nicht dreimal so hoch wie breit")
        last = tower[-1]
        gallery = [o for o in objs if centred(o) and all(o is not t for t in tower)
                   and o["size"][2] < 0.4 * max(o["size"][:2]) and max(o["size"][:2]) > 1.1 * max(last["size"][:2])
                   and abs(o["center"][2] - last["bbox_max"][2]) < 0.15 * (hi[2] - lo[2])
                   and (lamp is None or o["center"][2] < lamp["center"][2])]
        if gallery:
            pts += 15
        else:
            notes.append("keine Galerie, die oben über den Turm hinausragt")
        doors = [o for o in objs if all(o is not t for t in tower) and o["bbox_min"][2] <= lo[2] + 0.1 * (hi[2] - lo[2])
                 and o["size"][2] < 0.4 * (hi[2] - lo[2]) and max(o["size"][:2]) < 0.8 * width
                 and o["center"][1] < ay - 0.3 * width and abs(o["center"][0] - ax) < 0.3 * width
                 and _touch(o, tower[0])]
        if doors:
            pts += 15
        else:
            notes.append("keine Tür unten vorn")
    if lamp:
        pts += 15
        if any(centred(o) and o is not lamp and o["center"][2] > lamp["center"][2]
               and o["bbox_max"][2] > lamp["bbox_max"][2] for o in objs):
            pts += 10
        else:
            notes.append("kein Dach über der Lampe")
    else:
        notes.append("keine gelbe Lampe auf der Turmachse")
    flo = _floating(objs)
    if not flo:
        pts += 10
    else:
        notes.append("schwebt: " + ", ".join(flo[:4]))
    return round(min(100.0, pts), 1), notes


def wheelbarrow(objs: list[Obj]) -> tuple[float, list[str]]:
    """Tray off the ground, one wheel in front (-y), two legs and two handles at the back (+y)."""
    notes: list[str] = []
    pts = 0.0

    def is_wheel(o: Obj) -> bool:
        x, y, z = o["size"]
        round_kind = str(o["kind"]).lower() in ("cylinder", "torus", "sphere") or (o["verts"] or 0) >= 24
        return bool(round_kind and z > 0.1 and abs(y - z) < 0.15 * z and x < 0.7 * z and o["bbox_min"][2] <= 0.05)

    wheels = [o for o in objs if is_wheel(o)]
    rest = [o for o in objs if all(o is not w for w in wheels)]
    if not rest:
        return 0.0, ["keine Wanne gefunden"]
    tray = max(rest, key=lambda o: o["size"][0] * o["size"][1])
    cx, cy = tray["center"][:2]
    if 0.1 <= tray["bbox_min"][2] <= 0.8:
        pts += 15
    else:
        notes.append("Wanne nicht über dem Boden")
    walls = [o for o in rest if o is not tray and _touch(o, tray) and o["bbox_max"][2] > tray["bbox_max"][2] + 0.05
             and max(o["size"][:2]) > 0.6 * min(tray["size"][:2]) and min(o["size"][:2]) < 0.3 * min(tray["size"][:2])]
    if (tray["verts"] or 0) > 8 or len(walls) >= 4:
        pts += 10
    else:
        notes.append("Wanne ist nicht hohl")
    front = [w for w in wheels if w["center"][1] < cy and abs(w["center"][0] - cx) < 0.2 * tray["size"][0]]
    if front:
        pts += 20
    else:
        notes.append("kein aufrechtes Rad vorn in der Mitte am Boden")
    if len(wheels) == 1:
        pts += 5
    elif wheels:
        notes.append(f"{len(wheels)} Räder statt 1")

    def pair(cands: list[Obj]) -> bool:
        w = tray["size"][0]
        return any(abs(a["center"][0] + b["center"][0] - 2 * cx) < 0.15 * w and abs(a["center"][0] - b["center"][0]) > 0.3 * w
                   for i, a in enumerate(cands) for b in cands[i + 1:])

    bars = [o for o in rest if o is not tray]
    if pair([o for o in bars if o["bbox_max"][1] > tray["bbox_max"][1] + 0.1 and o["size"][1] > 2 * o["size"][0]
             and o["bbox_min"][2] > 0.05]):
        pts += 20
    else:
        notes.append("kein Griffpaar, das nach hinten hinausragt")
    if pair([o for o in bars if o["bbox_min"][2] <= 0.05 and o["center"][1] > cy and o["size"][2] > o["size"][0]]):
        pts += 15
    else:
        notes.append("kein Stützenpaar hinten")
    if len(_groups(objs)) == 1:
        pts += 15
    else:
        notes.append(f"zerfällt in {len(_groups(objs))} Teile")
    return round(min(100.0, pts), 1), notes


# Dev tasks are used to improve prompts and tools. Test tasks only confirm an improvement at the end.
DEV_TASKS = ("snowman", "chest")
TEST_TASKS = ("table", "lighthouse", "wheelbarrow")
GRADERS = {"snowman": snowman, "chest": chest, "table": table, "lighthouse": lighthouse, "wheelbarrow": wheelbarrow}
