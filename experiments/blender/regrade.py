"""Grade the stored scenes again after a grader change; keeps the first score as score_first.

  .venv/bin/python experiments/blender/regrade.py [blueprint-results.jsonl]

Not while a run is writing to the same file.
"""

import json
import sys
from pathlib import Path

from grade import GRADERS

HERE = Path(__file__).parent


def main() -> None:
    path = HERE / (sys.argv[1] if len(sys.argv) > 1 else "results.jsonl")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        scene = HERE / r["work"] / "scene.json"
        if r.get("error") or r["task"] not in GRADERS or not scene.exists():
            continue
        score, notes = GRADERS[r["task"]](json.loads(scene.read_text(encoding="utf-8"))["objects"])
        if score != r["score"]:
            print(f"{r['work']}: {r['score']} -> {score}")
            r.setdefault("score_first", r["score"])
            r["score"], r["notes"] = score, notes
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)


if __name__ == "__main__":
    main()
