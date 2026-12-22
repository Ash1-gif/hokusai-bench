"""Plans instead of single templates: one plan per kind of thing, with fields to choose from, joints and motions.

A plan is a module with FIELDS (allowed values, the first one is the default) and make(fields, rng) -> Thing.
A model only fills in the fields. Every combination is built by code, so it cannot fall apart.
Coordinates are metres: x to the right, -y is the front, z up.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Thing:
    """Parts hang on joints, joints form a tree. A role such as leg_front_left says what a joint is for."""
    joints: dict[str, dict] = field(default_factory=dict)
    parts: list[dict] = field(default_factory=list)
    motions: dict[str, dict] = field(default_factory=dict)

    def joint(self, role: str, at, parent: str | None = None) -> str:
        self.joints[role] = {"at": [round(float(v), 4) for v in at], "parent": parent}
        return role

    def part(self, joint: str, shape: str, size, at, color: str, rot=(0, 0, 0), level: int = 1) -> None:
        size = [size] * 3 if isinstance(size, (int, float)) else size
        self.parts.append({"joint": joint, "shape": shape, "size": [round(float(v), 4) for v in size], "color": color, "level": level,
                           "at": [round(float(v), 4) for v in at], "rot": [round(float(v), 2) for v in rot]})

    def limb(self, joint: str, a, b, thick: float, color: str, level: int = 1, end: float | None = None) -> None:
        """A round limb from a to b with a ball at each end, so that joints stay closed when they turn."""
        d = [q - p for p, q in zip(a, b)]
        length = math.sqrt(sum(v * v for v in d))
        tilt, turn = math.degrees(math.acos(max(-1, min(1, d[2] / length)))), math.degrees(math.atan2(d[1], d[0]))
        end = end or thick
        self.part(joint, "taper", (thick, thick, length), [(p + q) / 2 for p, q in zip(a, b)], color, (0, tilt, turn), level)
        self.parts[-1]["ratio"] = round(end / thick, 3)
        self.part(joint, "ball", thick, a, color, level=level)
        self.part(joint, "ball", end, b, color, level=level)


def complete(fields: dict, wanted: dict) -> dict:
    """Unknown or missing values fall back to the default."""
    return {k: wanted[k] if wanted.get(k) in values else values[0] for k, values in fields.items()}


def schema(fields: dict) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(fields),
            "properties": {k: {"type": "string", "enum": values} for k, values in fields.items()}}
