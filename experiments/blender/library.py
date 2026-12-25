"""Collect templates for small models: objects of blueprint.LIBRARY that a vision model recognised.

  .venv/bin/python experiments/blender/library.py --model qwen4-35b-a3b-iq2_s

Reads blueprint-results.jsonl and blind-results.jsonl, writes library.json.
"""

import argparse
import json

from blueprint import HERE, LIBRARY, LIBRARY_FILE


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="the model that built the templates")
    a = ap.parse_args()

    def rows(name: str) -> list[dict]:
        return [json.loads(line) for line in (HERE / name).read_text(encoding="utf-8").splitlines()]

    seen = {r["work"] for r in rows("blind-results.jsonl") if r.get("rank")}
    out = {}
    for r in rows("blueprint-results.jsonl"):
        if r["model"] == a.model and r["task"] in LIBRARY and r["work"] in seen and r["task"] not in out:
            answer = json.loads((HERE / r["work"] / "trace.json").read_text(encoding="utf-8"))[-1]["answer"]
            out[r["task"]] = json.loads(answer)["parts"]
    LIBRARY_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} von {len(LIBRARY)} Vorlagen übernommen. Nicht erkannt: {', '.join(sorted(set(LIBRARY) - set(out))) or 'keine'}")


if __name__ == "__main__":
    main()
