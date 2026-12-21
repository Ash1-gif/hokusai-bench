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
    if mn > 0.75:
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
    gaps = [f"{stack[i + 1]['name']}" for i in range(n - 1) if not _touch(stack[i], stack[i + 1], 0.03)]
    if n >= 2 and not gaps:
        pts += 10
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
        noses = [o for o in front if _hue(o["color"]) in ("orange", "red", "yellow")]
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
    body = boxes[0]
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
    lids = [o for o in boxes[1:] if o["bbox_max"][2] > body["bbox_max"][2] and _touch(o, body, 0.06)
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


GRADERS = {"snowman": snowman, "chest": chest}
