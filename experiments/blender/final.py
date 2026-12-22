"""The final test: table, lighthouse and wheelbarrow, kept away from every rule and every template until now. Run once.

  .venv/bin/python experiments/blender/final.py make qwen3.5-9b | make qwen4 | judge | report

Runs the app's own code. Written down before the first result:
- exact: the order of run.py with all its conditions, three seeds, points 0 to 100 from grade.py. Goal of the plan: 75 for the small
  model, 90 for the large one, as the mean over all three objects.
- short: "Build a lighthouse", one seed. The judge (world.py) sees only pictures and has three guesses.
- Nothing is repeated or tuned after looking. A failed build counts as 0 points and as not recognised.
Results: final-results.jsonl.

Restarted once, on 22 December, at the user's wish: the first table of the 9B (10 points, final-results-stopped.jsonl) showed that the
builder ignored heights of parts that stand "on the ground". That was fixed and the test started again, with fewer seeds because the
time was limited. So the table is no longer a fully neutral test.
"""

import json
import sys
import tempfile
import time
from pathlib import Path

import world
from blueprint import HERE
from grade import GRADERS
from run import TASKS

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.euler import studio

SHORT = {"table": "Build a table with four chairs", "lighthouse": "Build a lighthouse", "wheelbarrow": "Build a wheelbarrow"}
NAMES = {"table": r"table|dining|furniture", "lighthouse": "lighthouse|light house|beacon", "wheelbarrow": "wheelbarrow|barrow"}
world.OUT = HERE / "final-results.jsonl"
# The other names are only there so that the choice among eight stays a choice.
world.THINGS = {**{f"{n} {k}{i}": ("", rx) for n, rx in NAMES.items() for k, c in (("exact", 3), ("short", 1)) for i in range(c)}}


def make(wanted: str) -> None:
    events = []
    studio.emit = lambda kind, **k: events.append((kind, k))
    done = {(r["model"], r["name"]) for r in world.results("build") + world.results("failed")}
    with tempfile.TemporaryDirectory() as tmp:
        studio.data_dir = lambda: Path(tmp)
        s = studio.Studio(load_config())
        s.level = 3
        model = next(m["name"] for m in s.usable() if m["name"].lower().startswith(wanted) and m["fits"])
        real, seed = s.ask, 0
        s.ask = lambda msgs, schema, temperature, _: real(msgs, schema, temperature, seed)
        try:
            for name in sorted(world.THINGS, key=lambda n: n.split()[1]):  # every object once before any twice
                if (model, name) in done:
                    continue
                task, kind = name.split()
                order = TASKS[task] if kind.startswith("exact") else SHORT[task]
                seed = 42 + int(kind[-1])
                events.clear()
                t0, points, notes, error = time.perf_counter(), 0.0, [], None
                try:
                    s.make(order, model, "auto")
                    seconds = round(time.perf_counter() - t0, 1)
                    points, notes = GRADERS[task](s.blender.call({"op": "scene"})["objects"])
                    folder = HERE / "work" / f"world-{model}"
                    folder.mkdir(parents=True, exist_ok=True)
                    for view in ("iso", "front"):
                        s.blender.call({"op": "render", "path": str(folder / f"{name}-{view}.png"), "size": 512, "view": view}, timeout=120)
                except Exception as exc:  # noqa: BLE001 - counts as failed, the next one goes on
                    seconds, error = round(time.perf_counter() - t0, 1), f"{type(exc).__name__}: {str(exc)[:160]}"
                start = next((k["template"] for kind_, k in events if kind_ == "start"), None)
                print(f"{name:20s} {points:5.1f}  {seconds:5.0f} s  Start {start}  {error or notes}", flush=True)
                world.save({"kind": "failed" if error else "build", "arm": model, "model": model, "name": name, "points": points, "notes": notes, "seconds": seconds,
                            "start": start, "error": error, "answer": None if error else s.content(s.object["versions"][-1])})
        finally:
            s.close()


def judge() -> None:
    with world.serve(world.JUDGE, 1, 8192, True) as server:
        world.judge(ChatClient(server.base_url, server.api_key, timeout_s=600))


def report() -> None:
    rows, seen = world.results("build") + world.results("failed"), {(r["arm"], r["name"]): r for r in world.results("judge")}
    for model in dict.fromkeys(r["model"] for r in rows):
        means = []
        for task in NAMES:
            r = [x for x in rows if x["model"] == model and x["name"].startswith(task)]
            exact, known = [x["points"] for x in r if "exact" in x["name"]], [x["name"] for x in r if (j := seen.get((model, x["name"]))) and j["rank"]]
            means.append(sum(exact) / max(1, len(exact)))
            print(f"{model:24s} {task:12s} exact {means[-1]:5.1f} ({min(exact, default=0):.0f} to {max(exact, default=0):.0f}, n {len(exact)})  "
                  f"recognised exact {sum('exact' in n for n in known)} of {len(exact)}, short {sum('short' in n for n in known)} of {len(r) - len(exact)}  "
                  f"{sorted(x['seconds'] for x in r)[len(r) // 2]:.0f} s")
        print(f"{model:24s} mean {sum(means) / 3:.1f}")


if __name__ == "__main__":
    {"make": lambda: make(sys.argv[2]), "judge": judge, "report": report}[sys.argv[1]]()
