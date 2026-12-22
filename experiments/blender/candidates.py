"""Blind check for new templates: only what the judge names among three guesses may enter the collection.

  .venv/bin/python experiments/blender/candidates.py render | judge | report

Candidates: template-candidates.json ("hold" = left out, with the reason). Results: candidates-results.jsonl.
The judge and its questions are those of world.py. Accepted answers (MORE) were written before the first result.
"""

import json
import sys

import world
from blueprint import HERE

from atelier.client import ChatClient
from atelier.euler import parts as P
from atelier.euler.blender import Blender

MORE = {"potion": "bottle|flask", "barrel": "keg", "campfire": "fire", "church_bell": "bell", "horseshoe_magnet": "magnet", "globe_on_a_stand": "globe",
        "camping_tent": "tent", "hot_air_balloon": "balloon", "trophy": "goblet", "kite": "kite", "turtle": "tortoise", "bee": "wasp|insect",
        "violin": "cello|viola", "trumpet": "horn", "well": "wishing well", "catapult": "trebuchet"}
CANDIDATES = {n: c for n, c in json.loads((HERE / "template-candidates.json").read_text(encoding="utf-8")).items() if "hold" not in c}
world.OUT = HERE / "candidates-results.jsonl"
world.THINGS = {n: ("", c["en"] + ("|" + MORE[n] if n in MORE else "")) for n, c in CANDIDATES.items()}


def render() -> None:
    folder = HERE / "work" / "world-candidate"
    folder.mkdir(parents=True, exist_ok=True)
    done = {r["name"] for r in world.results("build")}
    with Blender() as b:
        for n, c in CANDIDATES.items():
            if n in done:
                continue
            problems = P.build(b, c["parts"])
            for view in ("iso", "front"):
                b.call({"op": "render", "path": str(folder / f"{n}-{view}.png"), "size": 512, "view": view}, timeout=120)
            world.save({"kind": "build", "arm": "candidate", "name": n, "seconds": 0, "problems": problems})


if __name__ == "__main__":
    if sys.argv[1] == "render":
        render()
    elif sys.argv[1] == "judge":
        with world.serve(world.JUDGE, 1, 8192, True) as server:
            world.judge(ChatClient(server.base_url, server.api_key, timeout_s=600))
    else:
        world.report()
