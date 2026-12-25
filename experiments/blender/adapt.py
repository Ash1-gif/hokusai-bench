"""Does the collection help the small model? The same sixteen orders with a template and invented from scratch.

  .venv/bin/python experiments/blender/adapt.py make [model] | judge | report

Runs the app's own code (src/atelier/euler/studio.py): start search, animal question, model, Blender. Every order names a kind that
has a template and two wishes. Orders and accepted answers were written before the first result. The judge names the object blind
(world.py), then it sees the order and says which wishes are fulfilled. Results: adapt-results.jsonl.
"""

import json
import sys
import tempfile
import time
from pathlib import Path

import world
from blueprint import HERE

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.euler import studio

ORDERS = {  # template: (order, wish 1, wish 2, accepted names)
    "turtle": ("Build a blue turtle with a red hat", "the turtle is mainly blue", "it wears a red hat", "turtle|tortoise"),
    "cannon": ("Build an old rusty brown cannon with a flag on it", "the cannon is rusty brown", "there is a flag on it", "cannon"),
    "potion": ("Build a green potion with a skull on the bottle", "the liquid or bottle is green", "a skull or skull-like sign is on it", "potion|bottle|flask|elixir"),
    "barrel": ("Build a blue barrel with golden hoops", "the barrel is blue", "the hoops are golden", "barrel|keg|cask"),
    "mushroom": ("Build a purple mushroom with a very long stem", "the cap is purple", "the stem is very long", "mushroom|toadstool"),
    "spider": ("Build a green spider with big yellow eyes", "the spider is green", "it has big yellow eyes", "spider"),
    "hot_air_balloon": ("Build a yellow hot air balloon with a blue stripe around it", "the balloon is yellow", "a blue stripe runs around it", "balloon"),
    "gift_box": ("Build a white gift box with a black bow", "the box is white", "the bow is black", "gift|present"),
    "submarine": ("Build a pink submarine with two periscopes", "the submarine is pink", "it has two periscopes", "submarine"),
    "snowman": ("Build a snowman with a green scarf and a broom", "the scarf is green", "there is a broom", "snowman"),
    "camping_tent": ("Build a green tent with a small chimney", "the tent is green", "it has a chimney", "tent"),
    "crown": ("Build a silver crown with blue gems", "the crown is silver", "the gems are blue", "crown|tiara"),
    "skateboard": ("Build a black skateboard with red wheels", "the board is black", "the wheels are red", "skateboard"),
    "frog": ("Build an orange frog with a small crown", "the frog is orange", "it wears a crown", "frog|toad"),
    "carrot": ("Build a purple carrot with a face", "the carrot is purple", "it has a face", "carrot"),
    "well": ("Build a well with a blue roof and a red bucket", "the roof is blue", "the bucket is red", r"\bwell\b"),
}
MODEL = "qwen3.5-9b"
WISH = {"type": "object", "additionalProperties": False, "required": ["seen", "first", "second"], "properties": {
    "seen": {"type": "string", "maxLength": 300}, "first": {"type": "string", "enum": ["yes", "no"]}, "second": {"type": "string", "enum": ["yes", "no"]}}}
world.OUT = HERE / "adapt-results.jsonl"
world.THINGS = {n: ("", o[3]) for n, o in ORDERS.items()}


def make(wanted: str) -> None:
    events = []
    studio.emit = lambda kind, **k: events.append((kind, k))
    with tempfile.TemporaryDirectory() as tmp:
        studio.data_dir = lambda: Path(tmp)
        s = studio.Studio(load_config())
        s.level = 3
        model = next(m["name"] for m in s.usable() if m["name"].lower().startswith(wanted))
        real = s.ask
        log: list[tuple[float, int]] = []

        def ask(*a):
            t = time.perf_counter()
            r = real(*a)
            log.append((round(time.perf_counter() - t, 1), len(r["text"])))
            return r
        s.ask = ask
        done = {(r["arm"], r["name"]) for r in world.results("build")}
        try:
            for name, (order, *_) in ORDERS.items():
                for arm, start in (("template", "auto"), ("free", "free")):
                    if (arm, name) in done:
                        continue
                    events.clear(), log.clear()
                    t0, error = time.perf_counter(), None
                    try:
                        s.make(order, model, start)
                    except Exception as exc:  # noqa: BLE001 - note it, go on with the next order
                        error = f"{type(exc).__name__}: {str(exc)[:160]}"
                    seconds = round(time.perf_counter() - t0, 1)
                    base = next((k["template"] for kind, k in events if kind == "start"), None)
                    print(f"{arm:9s} {name:16s} Start {base}  {seconds} s  {log}  {error or s.problems or ''}", flush=True)
                    if error:
                        world.save({"kind": "failed", "arm": arm, "name": name, "seconds": seconds, "error": error})
                        continue
                    folder = HERE / "work" / f"world-{arm}"
                    folder.mkdir(parents=True, exist_ok=True)
                    for view in ("iso", "front"):
                        s.blender.call({"op": "render", "path": str(folder / f"{name}-{view}.png"), "size": 512, "view": view}, timeout=120)
                    world.save({"kind": "build", "arm": arm, "name": name, "order": order, "start": base, "model": model, "seconds": seconds,
                                "asks": list(log), "problems": s.problems, "answer": s.content(s.object["versions"][-1])})
        finally:
            s.close()


def judge() -> None:
    with world.serve(world.JUDGE, 1, 8192, True) as server:
        client = ChatClient(server.base_url, server.api_key, timeout_s=600)
        world.judge(client)
        done = {(r["arm"], r["name"]) for r in world.results("wish")}
        for r in world.results("build"):
            if (r["arm"], r["name"]) in done:
                continue
            order, one, two, _ = ORDERS[r["name"]]
            text = (f"Two views of a simple 3D model. The order was: {order}. Say briefly what you see. Then answer strictly from the pictures: "
                    f"first: {one}? second: {two}?")
            c = client.chat([{"role": "user", "content": [*world.pictures(HERE / "work" / f"world-{r['arm']}", r["name"]), {"type": "text", "text": text}]}],
                            max_tokens=300, temperature=0, seed=42, reasoning="off",
                            response_format={"type": "json_schema", "json_schema": {"name": "wish", "strict": True, "schema": WISH}})
            world.save({"kind": "wish", "arm": r["arm"], "name": r["name"], **json.loads(c.content)})


def report() -> None:
    world.report()
    for arm in ("template", "free"):
        w, failed = [r for r in world.results("wish") if r["arm"] == arm], sum(r["arm"] == arm for r in world.results("failed"))
        print(f"{arm:9s} Wünsche erfüllt {sum((r['first'] == 'yes') + (r['second'] == 'yes') for r in w)} von {2 * len(w)}, "
              f"beide {sum(r['first'] == r['second'] == 'yes' for r in w)} von {len(w)}, abgebrochen {failed}")


if __name__ == "__main__":
    {"make": lambda: make(sys.argv[2] if len(sys.argv) > 2 else MODEL), "judge": judge, "report": report}[sys.argv[1]]()
