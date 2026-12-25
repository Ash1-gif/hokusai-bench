"""A small model describes animals that the rules never heard of; code builds them. Does one rule set hold for all?

  .venv/bin/python experiments/blender/plans/fill.py --model qwen3.5-9b OUT_DIR

ANIMALS was written before the first run. None of them is in fourlegs.KNOWN, and no rule was made for one of them.
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent)]

from build import build  # noqa: E402
from host import Blender  # noqa: E402
from run import LLAMA, MODELS  # noqa: E402

from atelier.client import ChatClient  # noqa: E402
from atelier.config import load_config  # noqa: E402
from atelier.detect import gguf  # noqa: E402
from atelier.server import LlamaServer, server_args  # noqa: E402
from plans import fourlegs  # noqa: E402

ANIMALS = {"fox": "Build a fox.", "giraffe": "Build a giraffe.", "rhino": "Baue ein Nashorn.", "cow": "Baue eine schwarz-weiße Kuh.",
           "deer": "Build a deer with big antlers.", "zebra": "Build a zebra.", "camel": "Baue ein Kamel.", "mouse": "Build a tiny grey mouse.",
           "polar bear": "Baue einen Eisbären.", "sheep": "Build a sheep.", "leopard": "Build a leopard.", "dachshund": "Baue einen süßen Dackelwelpen."}
SCHEMA = {**fourlegs.SCHEMA, "required": [*fourlegs.SCHEMA["required"], "young", "cuteness"], "properties": {
    **fourlegs.SCHEMA["properties"], "young": {"type": "boolean"}, "cuteness": {"type": "integer", "minimum": 0, "maximum": 2}}}


def prompt(order: str) -> str:
    known = "\n".join(f"{n}: {json.dumps(f)}" for n, f in fourlegs.KNOWN.items())
    return (f"Describe the ordered animal by its proportions. All lengths are shares of the shoulder height.\n{fourlegs.GUIDE}\n"
            f"- young: true only if a baby animal is ordered\n- cuteness: 0 normal, 1 cute, 2 very cute, only if ordered\n\nExamples:\n{known}\n\nOrder: {order}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path), ap.add_argument("--model", default="qwen3.5-9b", choices=list(MODELS))
    a = ap.parse_args()
    out, cfg = a.out.resolve(), load_config()
    out.mkdir(parents=True, exist_ok=True)
    cfg["server"]["cache_ram_mb"] = 0
    args = server_args(gguf.inspect(MODELS[a.model]["path"]).to_dict(), cfg, None, 8192, False)
    with LlamaServer(str(LLAMA), args, out / "server.log") as server, Blender() as b:
        client = ChatClient(server.base_url, server.api_key, timeout_s=300)
        for i, (name, order) in enumerate(ANIMALS.items()):
            t0 = time.perf_counter()
            comp = client.chat([{"role": "user", "content": prompt(order)}], max_tokens=900, temperature=0.3, seed=42, reasoning="off",
                               response_format={"type": "json_schema", "json_schema": {"name": "animal", "strict": True, "schema": SCHEMA}})
            f = json.loads(comp.content)
            t1 = time.perf_counter()
            tris = build(b, fourlegs.make(f, random.Random(42), f["cuteness"], f["young"]), glb=out / f"{i:02d}-{name}.glb")
            b.call({"op": "render", "path": str(out / f"{i:02d}-{name}.png"), "size": 512, "view": "iso"}, timeout=120)
            (out / f"{i:02d}-{name}.fields.json").write_text(json.dumps({"order": order, "model": a.model, **f}, ensure_ascii=False, indent=1))
            print(f"{name:11s} {comp.output_tokens} Token {t1 - t0:.1f} s, Bau {time.perf_counter() - t1:.1f} s, {tris} Dreiecke", flush=True)
        client.close()


if __name__ == "__main__":
    main()
