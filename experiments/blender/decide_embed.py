"""Does a small embedding model find the template when plain code (decide.py) is undecided? Not while another model is loaded.

  .venv/bin/python experiments/blender/decide_embed.py                 # embedding model
  .venv/bin/python experiments/blender/decide_embed.py --ask qwen3.5-9b  # a language model on the same orders

Compares three ways on the same orders: code alone, embedding alone, code first and embedding for the rest. Runs on the CPU,
as on a weak laptop. The score of the best template is printed too: a limit for "nothing fits" must come from other orders
than these, so none is chosen here.
"""

import argparse
import json
import time
from pathlib import Path

import blind
import httpx
from blueprint import HERE
from decide import FRESH, decide
from pick import ORDERS, flat_none
from run import LLAMA, MODELS

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.detect import gguf
from atelier.server import LlamaServer, server_args

MODEL = Path.home() / "llm-bench/models/qwen3-embedding-0.6b/Qwen3-Embedding-0.6B-Q8_0.gguf"
TASK = "Instruct: Given an order for a 3D object, find the object that is the same kind of thing or built most like it\nQuery: "

# Typed into the design preview by a user, not by the author of the word lists. Three of them name no object at all.
USER = {"build a cake": ["cake"], "build a mechanical farm item": ["tractor", "windmill"], "build a food": ["cake", "burger"],
        "build raw material": []}


def language_model(name: str) -> None:
    names, cfg = sorted(json.loads((HERE / "library-claude.json").read_text(encoding="utf-8"))), load_config()
    cfg["server"]["cache_ram_mb"] = 0
    args = server_args(gguf.inspect(MODELS[name]["path"]).to_dict(), cfg, None, 4096, False)
    with LlamaServer(str(LLAMA), args, HERE / f"server-pick-{name}.log") as server:
        client = ChatClient(server.base_url, server.api_key, timeout_s=120)
        for label, orders in (("bekannte", ORDERS), ("frische", FRESH), ("vom Nutzer", USER)):
            t0, hit, both, empty, wrong = time.perf_counter(), 0, 0, 0, []
            fits = {o: [g for g in good if g in names] for o, good in orders.items()}
            for order, good in fits.items():
                got = flat_none(client, order, names)
                hit += got in good
                both += (decide(order, names, blind.WORDS) or got) in good
                empty += not good and got == "none"
                if got not in good and (good or got != "none"):
                    wrong.append(f"{order} = {got}")
            n = sum(map(bool, fits.values()))
            print(f"\n{label}: {name} allein {hit}/{n}, Code dann Modell {both}/{n}, richtig 'none' {empty}/{len(fits) - n}, "
                  f"{(time.perf_counter() - t0) / len(fits):.1f} s pro Auftrag\n  falsch: {'; '.join(wrong)}", flush=True)
        client.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ask", choices=list(MODELS))
    if name := ap.parse_args().ask:
        return language_model(name)
    names = sorted(json.loads((HERE / "library-claude.json").read_text(encoding="utf-8")))
    args = ["-m", str(MODEL), "-ngl", "0", "-c", "2048", "--embeddings", "--pooling", "last", "--no-webui"]
    with LlamaServer(str(LLAMA), args, HERE / "server-embed.log") as server:
        with httpx.Client(headers={"Authorization": f"Bearer {server.api_key}"}, timeout=120) as http:
            def embed(text: str) -> list[float]:
                reply = http.post(f"{server.base_url}/v1/embeddings", json={"input": text})
                reply.raise_for_status()
                v = reply.json()["data"][0]["embedding"]
                size = sum(x * x for x in v) ** .5
                return [x / size for x in v]

            library = {n: embed(f"{n}: {blind.WORDS[n].replace('|', ', ')}") for n in names}
            memory = next((line.split()[1] for line in Path(f"/proc/{server.proc.pid}/status").read_text().splitlines()
                           if line.startswith("VmRSS")), "0") if Path("/proc").exists() else "0"
            print(f"Laden {server.load_seconds or 0:.1f} s, Arbeitsspeicher {int(memory) / 1024:.0f} MB")
            for label, orders in (("bekannte", ORDERS), ("frische", FRESH), ("vom Nutzer", USER)):
                fits = {o: [g for g in good if g in names] for o, good in orders.items()}
                n, first, three, both, seconds, wrong, picks = sum(map(bool, fits.values())), 0, 0, 0, 0.0, [], {}
                scores = {True: [], False: []}
                for order, good in fits.items():
                    t0 = time.perf_counter()
                    q = embed(TASK + order)
                    seconds += time.perf_counter() - t0
                    rank = sorted(((sum(a * b for a, b in zip(q, v)), name) for name, v in library.items()), reverse=True)
                    picks[order] = [name for _, name in rank[:3]]
                    scores[bool(good)].append(rank[0][0])
                    code = decide(order, names, blind.WORDS)
                    if good:
                        first += rank[0][1] in good
                        three += any(name in good for _, name in rank[:3])
                        both += (code or rank[0][1]) in good
                        if rank[0][1] not in good:
                            wrong.append(f"{order} = {', '.join(name for _, name in rank[:3])}")
                print(f"\n{label}: Modell allein {first}/{n}, unter den ersten drei {three}/{n}, Code dann Modell {both}/{n}, "
                      f"{seconds / len(orders) * 1000:.0f} ms pro Auftrag")
                for fit, values in ((f, v) for f, v in scores.items() if v):
                    print(f"  bester Wert, {'Vorlage passt' if fit else 'nichts passt'}: "
                          f"{min(values):.2f} bis {max(values):.2f}, Mittel {sum(values) / len(values):.2f}")
                print("  falsch:", "; ".join(wrong))
                if orders is USER:
                    print("  Rangfolge:", picks)


if __name__ == "__main__":
    main()
