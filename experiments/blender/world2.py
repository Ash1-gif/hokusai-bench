"""The thirty random objects again with the app's parts language: free shapes, mirror and around (src/atelier/euler/parts.py).

  .venv/bin/python experiments/blender/world2.py light | full | judge | report   [--set dev | fresh] [--old]

dev is the draw of world.py, whose results had been seen when the new language was written. Only fresh allows a claim.
fresh: drawn with seed 2027 from the categories that were left, after the language was finished; accepted answers in world-fresh.json
were written before the first result. One of them, flowerpot, resembles an example in the new guide (daisy in a pot): count with and without it.
Results: dev in world-results.jsonl next to the others, fresh in world-fresh-results.jsonl. The judge is the one of world.py.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor

import world
from blueprint import HERE, SCHEMA as OLD_SCHEMA, build as old_build
from host import Blender as OldBlender

from atelier.client import ChatClient
from atelier.euler import parts as P
from atelier.euler.blender import Blender

FRESH_FILE = HERE / "world-fresh.json"  # name: accepted answers


def make(client: ChatClient, arm: str, name: str, old: bool) -> None:
    folder = HERE / "work" / f"world-{arm}"
    folder.mkdir(parents=True, exist_ok=True)
    msgs = world.order(name) if old else [{"role": "user", "content": P.order_text(f"Build a {name}.")}]
    t0, tokens, answer, problems = time.perf_counter(), 0, None, []
    with (OldBlender if old else Blender)() as b:
        for turn in (1, 2):
            comp = client.chat(msgs, max_tokens=4096, temperature=0.6, seed=42 + turn, reasoning="off", deadline=time.perf_counter() + 400,
                               response_format={"type": "json_schema", "json_schema": {"name": "parts", "strict": True, "schema": OLD_SCHEMA if old else P.SCHEMA}})
            tokens += comp.output_tokens or 0
            try:
                answer = json.loads(comp.content)
                problems = old_build(b, answer["parts"]) if old else P.build(b, answer["parts"])
            except (json.JSONDecodeError, KeyError) as exc:
                problems = [f"The list was not complete ({type(exc).__name__}). Be shorter."]
            if not problems:
                break
            msgs = [*msgs, {"role": "assistant", "content": comp.content},
                    {"role": "user", "content": "There were problems while building:\n- " + "\n- ".join(problems) + "\nGive the whole corrected list."}]
        for view in ("iso", "front"):
            b.call({"op": "render", "path": str(folder / f"{name}-{view}.png"), "size": 512, "view": view}, timeout=120)
    world.save({"kind": "build", "arm": arm, "name": name, "tokens": tokens, "seconds": round(time.perf_counter() - t0, 1), "problems": problems, "answer": answer})
    print(f"{arm:14s} {name:18s} {tokens} Token {time.perf_counter() - t0:.0f} s {len((answer or {}).get('parts', []))} Teile {problems or ''}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["light", "full", "judge", "report"])
    ap.add_argument("--set", default="dev", choices=["dev", "fresh"]), ap.add_argument("--old", action="store_true", help="the language of version 7")
    ap.add_argument("--tag", default="v8")
    a = ap.parse_args()
    if a.set == "fresh":  # own names and own file, so the judge chooses among fresh objects only
        world.THINGS = {n: ("", w) for n, w in json.loads(FRESH_FILE.read_text(encoding="utf-8")).items()}
        world.OUT = HERE / "world-fresh-results.jsonl"
    if a.phase == "report":
        return world.report()
    model, parallel, ctx = {"light": (world.LIGHT, 4, 8192), "full": (world.FULL, 2, 10240), "judge": (world.JUDGE, 1, 8192)}[a.phase]
    with world.serve(model, parallel, ctx, a.phase == "judge") as server:
        client = ChatClient(server.base_url, server.api_key, timeout_s=600)
        if a.phase == "judge":
            return world.judge(client)
        arm = f"{a.phase}-{'free' if a.old else a.tag}"
        done = {r["name"] for r in world.results("build") if r["arm"] == arm}
        todo = [n for n in world.THINGS if n not in done]

        def safe(name: str) -> None:
            try:
                make(client, arm, name, a.old)
            except Exception as exc:  # noqa: BLE001 - note it, go on
                print(f"{name}: Fehler {type(exc).__name__}: {str(exc)[:160]}", flush=True)
        with ThreadPoolExecutor(parallel) as pool:
            list(pool.map(safe, todo))


if __name__ == "__main__":
    main()
