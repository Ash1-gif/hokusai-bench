"""Motions, written once per way of moving. They only name roles, so a cat and a horse share one walk.

A motion maps a role to keys: (second, (rotation x, y, z in degrees)). A role the thing does not have is left out.
"""

import math

STEPS = 12


def wave(seconds: float, axis: int, angle: float, phase: float = 0.0, middle: float = 0.0, speed: int = 1) -> list:
    """One closed loop: the last key equals the first."""
    keys = []
    for i in range(STEPS * speed + 1):
        t = i / (STEPS * speed)
        r = [0.0, 0.0, 0.0]
        r[axis] = round(middle + angle * math.sin(2 * math.pi * (speed * t + phase)), 3)
        keys.append((round(t * seconds, 4), tuple(r)))
    return keys


def walk(seconds: float = 0.9, swing: float = 26) -> dict:
    """Four legs: diagonal pairs move together."""
    return {"leg_front_left": wave(seconds, 0, swing), "leg_back_right": wave(seconds, 0, swing),
            "leg_front_right": wave(seconds, 0, swing, 0.5), "leg_back_left": wave(seconds, 0, swing, 0.5),
            **{f"knee_{e}_{d}": wave(seconds, 0, 16, p + .25, -16) for e, d, p in
               (("front", "left", 0), ("back", "right", 0), ("front", "right", .5), ("back", "left", .5))},
            "head": wave(seconds, 0, 3, speed=2), "tail_1": wave(seconds, 2, 9), "tail_2": wave(seconds, 2, 12, -0.12),
            "tail_3": wave(seconds, 2, 14, -0.24)}


def idle(seconds: float = 3.6) -> dict:
    return {"head": wave(seconds, 1, 7), "tail_1": wave(seconds, 2, 10), "tail_2": wave(seconds, 2, 16, -0.12),
            "tail_3": wave(seconds, 2, 20, -0.24), "trunk_1": wave(seconds, 0, 6), "trunk_2": wave(seconds, 0, 9, -.1), "ear_left": wave(seconds, 1, 6, speed=3), "ear_right": wave(seconds, 1, -5, 0.2, speed=2)}


def fit(motion: dict, thing) -> dict:
    return {role: keys for role, keys in motion.items() if role in thing.joints}
