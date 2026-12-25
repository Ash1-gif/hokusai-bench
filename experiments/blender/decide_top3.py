"""The embedding model names three templates, a language model picks one of them or none. One model at a time.

  .venv/bin/python experiments/blender/decide_top3.py --models qwen3.5-9b

LATE was written after the tests in decide_embed.py and before the first run of this file. An empty list: nothing fits.
"""

import argparse
import json
import time

import blind
import httpx
from blueprint import HERE
from decide import FRESH, decide
from decide_embed import MODEL, TASK, USER
from pick import ORDERS, flat_none
from run import LLAMA, MODELS

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.detect import gguf
from atelier.server import LlamaServer, server_args

LATE = {
    "build a wild boar": ["pig"], "a big yellow digger for a construction site": ["excavator"], "make me a medieval fortress": ["castle"],
    "something to keep milk cold": ["fridge"], "I want an instrument with strings": ["guitar", "piano"],
    "a scooter for the city": ["motorcycle"], "build a swan": ["duck"], "a place where people pray": ["church", "temple"],
    "etwas zum Schreiben": ["pencil"], "ein Tier, das nachts jagt": ["owl", "cat"], "ein Fahrzeug für die Feldarbeit": ["tractor"],
    "Baue eine Waffe für einen Piraten.": ["sword", "cannon"], "etwas, womit man Nägel einschlägt": ["hammer"],
    "Baue einen Yachthafen-Kutter.": ["ship"], "Baue ein Geburtstagsgeschenk zum Essen.": ["cake"], "Baue eine Wüstenpflanze.": ["cactus"],
    "ein gemütlicher Platz zum Schlafen": ["bed"], "Baue einen Zeitmesser fürs Wohnzimmer.": ["clock"],
    "build a rainbow": [], "build a pair of scissors": [], "a soccer ball": [], "Baue eine Seifenblase.": [],
    "Baue einen Fallschirm.": [], "Baue eine Halskette.": []}
SETS = {"bekannte": ORDERS, "frische": FRESH, "vom Nutzer": USER, "ganz neue": LATE}


def shortlists(names: list[str]) -> dict[str, list[str]]:
    args = ["-m", str(MODEL), "-ngl", "0", "-c", "2048", "--embeddings", "--pooling", "last", "--no-webui"]
    with LlamaServer(str(LLAMA), args, HERE / "server-embed.log") as server:
        with httpx.Client(headers={"Authorization": f"Bearer {server.api_key}"}, timeout=120) as http:
            def embed(text: str) -> list[float]:
                reply = http.post(f"{server.base_url}/v1/embeddings", json={"input": text})
                reply.raise_for_status()
                return reply.json()["data"][0]["embedding"]  # already of length 1

            library = {n: embed(f"{n}: {blind.WORDS[n].replace('|', ', ')}") for n in names}
            out = {}
            for order in (o for orders in SETS.values() for o in orders):
                q = embed(TASK + order)
                out[order] = sorted(library, key=lambda n: -sum(a * b for a, b in zip(q, library[n])))[:3]
            return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3.5-9b"])
    a = ap.parse_args()
    names, cfg = sorted(json.loads((HERE / "library-claude.json").read_text(encoding="utf-8"))), load_config()
    cfg["server"]["cache_ram_mb"] = 0
    top = shortlists(names)
    for name in a.models:
        time.sleep(10)
        args = server_args(gguf.inspect(MODELS[name]["path"]).to_dict(), cfg, None, 4096, False)
        with LlamaServer(str(LLAMA), args, HERE / f"server-pick-{name}.log") as server:
            client = ChatClient(server.base_url, server.api_key, timeout_s=120)
            for label, orders in SETS.items():
                fits = {o: [g for g in good if g in names] for o, good in orders.items()}
                ways = {w: [0, 0] for w in ("nur Code", "nur kleines Modell", f"nur {name}", "drei, dann Wahl", "Code, drei, dann Wahl")}
                wrong, t0 = [], time.perf_counter()
                for order, good in fits.items():
                    code, choice = decide(order, names, blind.WORDS), flat_none(client, order, top[order])
                    answers = (code or "none", top[order][0], flat_none(client, order, names), choice, code or choice)
                    for way, got in zip(ways, answers):
                        ways[way][not good] += got in good if good else got == "none"
                    if answers[-1] not in (good or ["none"]):
                        wrong.append(f"{order} = {answers[-1]} aus {', '.join(top[order])}")
                n = sum(map(bool, fits.values()))
                print(f"\n{label} ({n} mit Vorlage, {len(fits) - n} ohne), {(time.perf_counter() - t0) / len(fits):.1f} s pro Auftrag")
                for way, (hit, empty) in ways.items():
                    print(f"  {way:24s} richtig {hit}/{n}, richtig 'none' {empty}/{len(fits) - n}")
                print("  falsch (letzter Weg):", "; ".join(wrong), flush=True)
            client.close()


if __name__ == "__main__":
    main()
