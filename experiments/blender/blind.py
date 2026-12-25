"""Blind check of finished pictures: a vision model says what it sees, without knowing the task.

It names its three best guesses freely. The code compares, the model never learns the task.
An estimate, kept apart from the measured points (same rule as the benchmark's jury).

Usage: .venv/bin/python experiments/blender/blind.py [--version 4]
Writes experiments/blender/blind-results.jsonl. Run it when no other model is loaded.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import time

import motifs
from run import HERE, LLAMA, MODELS

from atelier.client import ChatClient
from atelier.server import LlamaServer

JUDGE = "qwen3-vl-8b"
JUDGE_VERSION = 2  # 1 picked from a fixed list and called trees snowmen; 2 names the object freely, code compares
WORDS = {"snowman": "schneemann|snowman", "chest": "truhe|kiste|schatzkiste", "lamp": "lampe|leuchte|laterne", "tree": "baum|bäum",
         "house": "haus|hütte|gebäude|scheune", "car": "auto|wagen|fahrzeug|pkw|lkw|jeep", "mug": "tasse|becher|krug|mug",
         "well": "brunnen", "table": "tisch", "lighthouse": "leuchtturm", "wheelbarrow": "schubkarre|karre",
         "coach": "bus", "swan": "schwan|ente|vogel|gans", "doublebed": "bett", "armchair": "sessel|sofa|couch|stuhl|thron",
         "chapel": "kapelle|kirche", "stopsign": "schild", "dagger": "dolch|schwert|messer", "winebottle": "flasche",
         "weddingcake": "torte|kuchen", "sunflower": "blume|blüte", "oven": "ofen|herd", "spaceship": "rakete|raumschiff|raumfähre",
         # templates
         "rocket": "rakete|raumschiff", "mushroom": "pilz", "barrel": "fass|tonne", "bed": "bett", "train": "lok|zug|bahn",
         "truck": "lastwagen|lkw|laster|truck", "plane": "flugzeug|flieger", "dog": "hund|tier", "tent": "zelt",
         "cactus": "kaktus|kakteen", "windmill": "mühle", "castle": "burg|schloss|festung", "bucket": "eimer|kübel",
         "shelf": "regal", "sword": "schwert|dolch|messer", "streetsign": "schild", "pencil": "stift",
         "cake": "torte|kuchen", "duck": "ente|vogel", "sofa": "sofa|couch", "guitar": "gitarre", "campfire": "feuer",
         "bridge": "brücke", "teapot": "kanne",
         "bus": "bus", "tractor": "traktor|trecker", "ship": "schiff|boot",
         "helicopter": "hubschrauber|helikopter", "motorcycle": "motorrad|moped|roller", "cat": "katze|kater",
         "fish": "fisch|hai", "owl": "eule|uhu|vogel", "horse": "pferd|pony", "elephant": "elefant",
         "penguin": "pinguin", "flower": "blume|blüte", "pumpkin": "kürbis", "icecream": "eis",
         "burger": "burger|sandwich", "hammer": "hammer", "axe": "axt|beil", "shield": "schild",
         "crown": "krone", "key": "schlüssel", "clock": "uhr", "television": "fernseher|monitor|bildschirm|tv",
         "laptop": "laptop|notebook|computer", "fridge": "kühlschrank", "stove": "herd|ofen", "bathtub": "wanne",
         "mailbox": "briefkasten|postkasten|mailbox", "fence": "zaun", "church": "kirche|kapelle",
         "vase": "vase", "bottle": "flasche", "pan": "pfanne", "drum": "trommel",
         "piano": "klavier|piano|flügel", "telescope": "teleskop|fernrohr", "cannon": "kanone",
         # orders of the author comparison
         "blue_excavator": "bagger", "boar": "schwein|eber", "black_knight": "ritter|soldat|krieger|paladin",
         "marble_temple": "tempel", "soup_cauldron": "kessel|topf"}
PROMPT = ("Zwei Ansichten desselben einfachen 3D-Modells aus Grundformen. Was soll es darstellen? Beschreibe kurz, was du siehst, "
          "und nenne dann deine drei besten Vermutungen, die wahrscheinlichste zuerst, je ein bis zwei Wörter. "
          "aussehen: 0 (unförmig) bis 10 (stimmige Proportionen, sauber gebaut).")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["beschreibung", "vermutungen", "aussehen"], "properties": {
    "beschreibung": {"type": "string", "maxLength": 300},
    "vermutungen": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string", "maxLength": 40}},
    "aussehen": {"type": "integer", "enum": list(range(11))}}}


WORDS |= motifs.WORDS


def rank(task: str, guesses: list[str]) -> int | None:
    """Place of the right word among the guesses (1 to 3), None if it is not there."""
    return next((i for i, g in enumerate(guesses, 1) if re.search(WORDS[task], g.lower())), None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", type=int, default=4)
    ap.add_argument("--judge", default=JUDGE, help="second judge, for pictures of the first one's own model")
    ap.add_argument("--tasks", nargs="+", help="only these objects")
    a = ap.parse_args()
    out = HERE / "blind-results.jsonl"
    old = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    done = {r["work"] for r in old if r.get("judge_version") == JUDGE_VERSION and r["judge"] == a.judge}
    rows = [json.loads(line) for line in (HERE / "blueprint-results.jsonl").read_text(encoding="utf-8").splitlines()]
    todo = [r for r in rows if (not a.tasks or r["task"] in a.tasks) and r["version"] == a.version and not r.get("error") and r["work"] not in done and (HERE / r["work"] / "final-iso.png").exists()]
    if not todo:
        print("nichts zu prüfen")
        return
    m = MODELS[a.judge]
    srv = ["-m", str(m["path"]), "--mmproj", str(m["mmproj"]), "-ngl", "999", "-fa", "on", "-c", "8192", "-np", "1",
           "--no-webui", "--jinja", "--cache-ram", "0"]
    with LlamaServer(str(LLAMA), srv, HERE / "server-blind.log") as server:
        client = ChatClient(server.base_url, server.api_key, timeout_s=300)
        for r in todo:
            pics = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(
                (HERE / r["work"] / f"final-{v}.png").read_bytes()).decode()}} for v in ("iso", "front")]
            t0 = time.perf_counter()
            comp = client.chat([{"role": "user", "content": [*pics, {"type": "text", "text": PROMPT}]}], max_tokens=300,
                               temperature=0, seed=42, reasoning="off",
                               response_format={"type": "json_schema", "json_schema": {"name": "blind", "schema": SCHEMA}})
            try:
                v = json.loads(comp.content)
            except json.JSONDecodeError:
                continue
            rec = {"work": r["work"], "model": r["model"], "task": r["task"], "seed": r["seed"], "version": r["version"],
                   "variant": r.get("variant", ""), "judge_version": JUDGE_VERSION, "score": r["score"], "judge": a.judge, "self_judged": r["model"] == a.judge,
                   "rank": rank(r["task"], v["vermutungen"]), **v, "seconds": round(time.perf_counter() - t0, 1)}
            with open(out, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"{r['model']:24s} {r.get('variant', ''):10s} {r['task']:8s} {r['seed']}: Platz {rec['rank'] or '–'} "
                  f"Aussehen {v['aussehen']} · {', '.join(v['vermutungen'])}", flush=True)
        client.close()


if __name__ == "__main__":
    main()
