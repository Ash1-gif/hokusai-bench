"""How well does a small model find the right template? Compares ways of asking, without Blender.

  .venv/bin/python experiments/blender/pick.py --models qwen3-vl-8b qwen3-4b

The orders are neither development nor test tasks. Each lists the templates that a person would accept; an empty list
means that nothing in the library fits and "none" is right. Not while another model is loaded.
"""

import argparse
import json
import time

import motifs
from blueprint import HERE, LIBRARY, LIBRARY_FILE
from run import LLAMA, MODELS

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.detect import gguf
from atelier.server import LlamaServer, server_args

CATEGORIES = {
    "vehicles on land": ["truck", "train", "bus", "tractor", "motorcycle", "cannon"],
    "aircraft and ships": ["rocket", "plane", "helicopter", "ship"],
    "animals": ["dog", "duck", "cat", "fish", "owl", "horse", "elephant", "penguin"],
    "plants and nature": ["mushroom", "cactus", "flower", "pumpkin", "campfire"],
    "buildings and structures": ["tent", "windmill", "castle", "church", "bridge", "fence"],
    "furniture and household devices": ["bed", "shelf", "sofa", "clock", "television", "laptop", "fridge", "stove", "bathtub", "piano"],
    "containers and dishes": ["barrel", "bucket", "teapot", "vase", "bottle", "pan"],
    "food": ["cake", "icecream", "burger"],
    "tools, weapons and small items": ["sword", "hammer", "axe", "shield", "crown", "key", "pencil", "guitar", "drum", "telescope"],
    "things on a pole": ["streetsign", "mailbox"],
}
for _name, _group in motifs.MOTIFS.items():
    CATEGORIES[_name] = [*CATEGORIES.get(_name, []), *_group]
ORDERS = {
    "Baue einen Reisebus.": ["bus"], "Baue ein Polizeiauto.": ["bus", "truck"], "Baue einen Traktor mit rotem Dach.": ["tractor"],
    "Baue einen Panzer.": ["cannon", "tractor", "truck"], "Baue ein Segelflugzeug.": ["plane"], "Baue ein Ruderboot.": ["ship"],
    "Baue ein Raumschiff.": ["rocket", "plane"], "Baue einen Schwan.": ["duck"], "Baue einen Löwen.": ["cat", "dog", "horse"],
    "Baue einen Hai.": ["fish"], "Baue einen Papagei.": ["owl", "duck"], "Baue eine Sonnenblume.": ["flower"],
    "Baue eine Ritterburg mit vier Türmen.": ["castle"], "Baue eine Kapelle.": ["church"], "Baue eine Scheune.": ["church", "castle"],
    "Baue ein Doppelbett.": ["bed"], "Baue einen gemütlichen Sessel.": ["sofa"], "Baue einen Kleiderschrank.": ["fridge", "shelf"],
    "Baue einen Computerbildschirm.": ["television", "laptop"], "Baue einen Backofen.": ["stove"],
    "Baue eine Gießkanne.": ["teapot", "bucket"], "Baue einen Kochtopf.": ["pan", "bucket", "teapot"],
    "Baue eine Weinflasche.": ["bottle"], "Baue eine Hochzeitstorte.": ["cake"], "Baue einen Dolch.": ["sword"],
    "Baue einen Vorschlaghammer.": ["hammer"], "Baue eine Geige.": ["guitar"], "Baue ein Stoppschild.": ["streetsign"],
    "Baue eine Wanduhr.": ["clock"], "Baue einen Gartenzaun.": ["fence"], "Baue einen Whirlpool.": ["bathtub"],
    "Baue eine Wolke.": [], "Baue einen Regenbogen.": [], "Baue eine Brille.": [], "Baue einen Fußball.": [],
    "Baue eine Schaufensterpuppe.": []}


def ask(client: ChatClient, prompt: str, options: list[str]) -> str:
    schema = {"type": "object", "additionalProperties": False, "required": ["answer"],
              "properties": {"answer": {"type": "string", "enum": options}}}
    comp = client.chat([{"role": "user", "content": prompt}], max_tokens=60, temperature=0, seed=42, reasoning="off",
                       response_format={"type": "json_schema", "json_schema": {"name": "pick", "strict": True, "schema": schema}})
    return json.loads(comp.content)["answer"]


def ask_with_reason(client: ChatClient, prompt: str, options: list[str]) -> str:
    """First name the visible parts of the ordered object, then choose."""
    schema = {"type": "object", "additionalProperties": False, "required": ["parts_of_ordered_object", "answer"],
              "properties": {"parts_of_ordered_object": {"type": "string", "maxLength": 160},
                             "answer": {"type": "string", "enum": options}}}
    comp = client.chat([{"role": "user", "content": prompt}], max_tokens=160, temperature=0, seed=42, reasoning="off",
                       response_format={"type": "json_schema", "json_schema": {"name": "pick", "strict": True, "schema": schema}})
    return json.loads(comp.content)["answer"]


NONE = " Answer none if no object on the list is built in a similar way."


def flat(client, order, names):
    return ask(client, f"Order: {order}\nWhich of these objects has the most similar shape and parts? {', '.join(names)}", names)


def flat_none(client, order, names):
    return ask(client, f"Order: {order}\nWhich of these objects is the same kind of thing, or built most like it? "
                       f"{', '.join(names)}.{NONE}", [*names, "none"])


def reason_none(client, order, names):
    return ask_with_reason(client, f"Order: {order}\nFirst list the visible parts of the ordered object. Then answer which of these "
                                   f"objects is the same kind of thing, or built most like it: {', '.join(names)}.{NONE}",
                           [*names, "none"])


def two_steps(client, order, names):
    groups = {c: [n for n in ns if n in names] for c, ns in CATEGORIES.items()}
    groups = {c: ns for c, ns in groups.items() if ns}
    c = ask(client, f"Order: {order}\nWhich category does the ordered object belong to?\n"
            + "\n".join(f"- {c}: for example {', '.join(ns[:4])}" for c, ns in groups.items()), list(groups))
    return ask(client, f"Order: {order}\nWhich of these objects is the same kind of thing, or built most like it? "
                       f"{', '.join(groups[c])}.{NONE}", [*groups[c], "none"])


METHODS = {"flach (bisher)": flat, "flach mit none": flat_none, "erst Teile nennen": reason_none, "zwei Schritte": two_steps}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3-vl-8b", "qwen3-4b"])
    a = ap.parse_args()
    names = sorted(json.loads(LIBRARY_FILE.read_text(encoding="utf-8")))
    cfg = load_config()
    cfg["server"]["cache_ram_mb"] = 0
    for name in a.models:
        model = gguf.inspect(MODELS[name]["path"]).to_dict()
        with LlamaServer(str(LLAMA), server_args(model, cfg, None, 4096, False), HERE / f"server-pick-{name}.log") as server:
            client = ChatClient(server.base_url, server.api_key, timeout_s=120)
            for label, method in METHODS.items():
                t0, wrong, hit, empty = time.perf_counter(), [], 0, 0
                for order, good in ORDERS.items():
                    got = method(client, order, names)
                    ok = got in good if [g for g in good if g in names] else got == "none"
                    hit += ok and bool(good)
                    empty += ok and not good
                    if not ok:
                        wrong.append(f"{order[5:-1]}={got}")
                n = sum(bool(g) for g in ORDERS.values())
                print(f"{name:12s} {label:18s} passend {hit}/{n}, richtig 'none' {empty}/{len(ORDERS) - n}, "
                      f"{(time.perf_counter() - t0) / len(ORDERS):.1f} s · falsch: {'; '.join(wrong)}", flush=True)
            client.close()
        time.sleep(10)


if __name__ == "__main__":
    main()
