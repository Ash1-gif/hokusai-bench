"""How much of the world can Euler build? Thirty objects drawn at random from the 1203 LVIS categories (seed 2026).

  .venv/bin/python experiments/blender/world.py full     # Qwen4: free, then a second try with and without seeing its picture
  .venv/bin/python experiments/blender/world.py light    # 9B: free, then with the description of a large model
  .venv/bin/python experiments/blender/world.py judge    # gemma4 guesses blind, then picks one of eight names
  .venv/bin/python experiments/blender/world.py report

No object was exchanged after the draw. Descriptions (THINGS, second value) and accepted answers (third value) were written
by Claude after the draw and before the first result. Results: world-results.jsonl, pictures: work/world-<arm>/.
"""

import argparse
import base64
import json
import random
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from blueprint import COMMON_EN, EXAMPLE, GUIDE, HERE, MORE_EXAMPLES, SCHEMA, build
from host import Blender
from run import LLAMA, MODELS

from atelier.client import ChatClient
from atelier.config import load_config
from atelier.detect import gguf
from atelier.server import LlamaServer, server_args

FULL, LIGHT, JUDGE = "qwen4-35b-a3b-iq2_s", "qwen3.5-9b", "gemma4-26b-a4b"
OUT = HERE / "world-results.jsonl"
THINGS = {
    "chime": ("Two dark wooden posts on a flat base, joined by a wooden beam on top. Below the beam hang five golden vertical tubes side by side, each shorter than the one before.", "chime|gong|xylophone|glockenspiel|tubular bell"),
    "stereo speaker": ("A tall black box, twice as high as wide. On the front two round flat discs above each other: a small grey one near the top, a large dark grey one below, each with a small dome in the middle and a lighter ring around it.", "speaker|loudspeaker"),
    "sugar bowl": ("A round white bowl on a small foot ring, with a slightly wider rim. A flat lid with a small ball as knob on top. Two small ring handles left and right.", "sugar bowl|sugar pot|sugar"),
    "table lamp": ("A round flat base, a thin upright pole three times as high as the base is wide, and on top a wide cream cone cut off at the top as shade, wider than the base.", "lamp"),
    "identity card": ("A thin flat upright card, wider than high, white. A blue stripe along the top edge. On the left a small portrait: grey square with a head and shoulders. On the right three thin dark lines of text.", r"\bid\b|identity|identification|card|badge|licen[cs]e"),
    "fleece": ("A thick soft sweater: a wide body box in light blue, two sleeves hanging down left and right from the shoulders, a high collar ring on top, a dark vertical zip line down the front.", "fleece|sweater|jacket|pullover|hoodie|coat|sweatshirt"),
    "vest": ("A sleeveless garment: a flat dark body box, narrower at the shoulders, open arm holes on both sides, a white V at the neck, and four small golden buttons in a vertical line down the front.", "vest|waistcoat"),
    "racket": ("A long thin handle with dark grip at the bottom, a thin shaft, and at the top a large upright ring. Thin white strings cross inside the ring, some vertical, some horizontal.", "racket|racquet"),
    "wedding cake": ("Three round white tiers, each clearly smaller than the one below, on a flat silver plate. Pink pearls around the lower edge of every tier. On top two tiny figures, one black, one white.", "cake"),
    "chocolate truffle": ("A small dark brown ball, slightly dusted, sitting in a low light brown paper cup that is wider at the top. A few tiny lighter crumbs on the ball.", "truffle|chocolate|praline|bonbon"),
    "starfish": ("Lies flat on the ground: a small orange disc in the middle and five long cones around it, evenly spread like a star, pointing outwards. Small light dots on top.", "starfish|sea star"),
    "salad bowl": ("A wide, low, open bowl of light wood, three times as wide as high. Inside green leaves as flattened balls, with small red tomato balls and a few white rings on top.", "salad|bowl|plate"),
    "generator": ("A portable generator: a yellow box engine inside a frame of black tubes, one tube along each edge. A black fuel tank on top with a round cap, a front panel with two round sockets and a red switch, two small wheels at one end.", "generator|engine|motor"),
    "alligator": ("A long low green animal: long flat body, a long tail getting thinner, four short legs to the sides, a long flat snout as long as the head. Two eyes stand up on top of the head. A row of small dark cones along the back and tail, white teeth along the snout.", "alligator|crocodile|gator"),
    "bulletin board": ("A wide upright cork-brown board with a wooden frame around all four edges. On it several small thin papers in white, yellow and pink, each held by a small red ball as pin.", "board"),
    "cayenne pepper": ("A long thin bright red pepper lying down: a cylinder that becomes a long pointed cone, slightly bent. At the thick end a small green cap and a short thin green stem.", "pepper|chili|chilli|chile|cayenne|paprika"),
    "jacket": ("A dark blue garment: a wide body box, two long sleeves hanging from the shoulders at both sides, a collar around the neck opening, a silver zip line down the middle of the front and two pocket flaps.", "jacket|coat|sweater|hoodie|fleece"),
    "cantaloupe": ("A large round ball, beige with a green tint, with thin lighter lines running from top to bottom like a globe. A short brown stem on top. Beside it a cut slice with orange flesh.", "melon|cantaloup"),
    "school bus": ("A long yellow box on four black wheels, with a lower short engine hood at the front. A row of dark windows along each side, a black stripe below the windows, a windscreen, two headlights and red lamps on the roof edge.", "bus"),
    "ashtray": ("A low round open glass dish, five times as wide as high, with a thick rim. Three small notches in the rim. A white cigarette with an orange end lies across the rim, a little grey ash inside.", "ashtray|ash tray"),
    "stapler": ("A long narrow low black base plate. Above it a long arm of the same length, joined at the back end and tilted open towards the front. A thin silver metal rail under the arm.", "stapler"),
    "life jacket": ("A bright orange sleeveless thick vest: two padded front halves with a gap between them, a padded collar behind the neck, and two or three black straps with buckles running across the front.", "life jacket|life vest|life preserver|vest|flotation"),
    "fedora": ("A hat: a wide thin round brim, and in the middle a crown, a little narrower at the top, with a dent on top. A black band around the crown just above the brim. Brown.", "fedora|hat"),
    "pitchfork": ("A very long thin upright wooden handle. At the top a short metal cross bar, and from it four thin, long, pointed metal prongs side by side, pointing up.", "pitchfork|fork|trident"),
    "griddle": ("A flat square black plate with a low rim around it, lying down, and a long straight handle at one side. On the plate parallel thin raised lines.", "griddle|grill|pan|skillet"),
    "napkin": ("A folded white cloth standing on a small plate: a triangle shape like a tent, made of a white cone with four soft folds, held by a golden ring around its middle.", "napkin|serviette"),
    "oil lamp": ("An old kerosene lamp: a round metal base with fuel tank, above it a glass chimney, bulging in the middle, with a small orange flame inside. A metal cap on top and a thin wire handle over everything.", "lamp|lantern"),
    "pastry": ("A croissant: a golden brown crescent lying down, made of five thick segments side by side, the middle one largest, the outer ones getting smaller and turned to the front.", "pastry|croissant|bread|danish|bun|roll|baked"),
    "taco": ("A folded yellow half disc standing on its round edge, open at the top. Between the two thin yellow sides brown meat, green lettuce, red tomato cubes and yellow cheese stick out along the top.", "taco"),
    "brownie": ("A thick dark brown square block, lower than wide, with a slightly lighter crust on top. Several small light brown nut pieces and dark chocolate cubes on the top. It lies on a small white plate.", "brownie|chocolate cake|cake"),
}
GUESS = {"type": "object", "additionalProperties": False, "required": ["seen", "guesses"], "properties": {
    "seen": {"type": "string", "maxLength": 300}, "guesses": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string", "maxLength": 40}}}}
AGAIN = {"type": "object", "additionalProperties": False, "required": ["faults", "parts"], "properties": {
    "faults": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 160}}, **SCHEMA["properties"]}}
SAME = ("Would somebody who does not know the order recognise a {name}? Name the worst faults of the object: wrong proportions, missing or "
        "badly placed parts, wrong colours. Then give the whole improved parts list.")
lock = Lock()


def pictures(folder, name: str) -> list[dict]:
    return [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode((folder / f"{name}-{v}.png").read_bytes()).decode()}}
            for v in ("iso", "front")]


def save(rec: dict) -> None:
    with lock, open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def results(kind: str) -> list[dict]:
    rows = [json.loads(line) for line in OUT.read_text(encoding="utf-8").splitlines()] if OUT.exists() else []
    return [r for r in rows if r["kind"] == kind]


def serve(name: str, parallel: int, ctx: int, vision: bool):
    cfg = load_config()
    cfg["server"]["cache_ram_mb"] = 0
    args = server_args(gguf.inspect(MODELS[name]["path"]).to_dict(), cfg, None, ctx * parallel, False)
    args[args.index("-np") + 1] = str(parallel)
    if vision and "--mmproj" not in args:
        args += ["--mmproj", str(MODELS[name].get("mmproj") or next(MODELS[name]["path"].parent.glob("mmproj*")))]
    return LlamaServer(str(LLAMA), args, HERE / f"server-world-{name}.log")


def make(client: ChatClient, arm: str, name: str, msgs: list, schema: dict) -> dict | None:
    """Ask, build, render, save. Problems while building go back once, as in blueprint.py."""
    folder = HERE / "work" / f"world-{arm}"
    folder.mkdir(parents=True, exist_ok=True)
    t0, tokens, answer, problems, msgs = time.perf_counter(), 0, None, ["keine Antwort"], list(msgs)
    with Blender() as b:
        for turn in (1, 2):
            comp = client.chat(msgs, max_tokens=4096, temperature=0.6, seed=42 + turn, reasoning="off", deadline=time.perf_counter() + 400,
                               response_format={"type": "json_schema", "json_schema": {"name": "parts", "strict": True, "schema": schema}})
            tokens += comp.output_tokens or 0
            try:
                answer = json.loads(comp.content)
                problems = build(b, answer["parts"])
            except (json.JSONDecodeError, KeyError) as exc:
                problems = [f"The list was not complete ({type(exc).__name__}). Be shorter."]
            if not problems:
                break
            msgs += [{"role": "assistant", "content": comp.content},
                     {"role": "user", "content": "There were problems while building:\n- " + "\n- ".join(problems) + "\nGive the whole corrected list."}]
        for view in ("iso", "front"):
            b.call({"op": "render", "path": str(folder / f"{name}-{view}.png"), "size": 512, "view": view}, timeout=120)
    save({"kind": "build", "arm": arm, "name": name, "tokens": tokens, "seconds": round(time.perf_counter() - t0, 1), "problems": problems, "answer": answer})
    print(f"{arm:12s} {name:18s} {tokens} Token {time.perf_counter() - t0:.0f} s {len((answer or {}).get('parts', []))} Teile"
          f"{' Probleme ' + str(len(problems)) if problems else ''}", flush=True)
    return answer


def order(name: str, text: str = "") -> list[dict]:
    more = "".join(f"\nExample {en}:\n{json.dumps(ex, ensure_ascii=False)}" for _, en, ex in MORE_EXAMPLES)
    return [{"role": "user", "content": f"Build a {name}.{' It looks like this: ' + text if text else ''}\n\n{COMMON_EN}\n\n"
             f"{GUIDE['en']}{json.dumps(EXAMPLE, ensure_ascii=False)}{more}"}]


def run_full(client: ChatClient, name: str) -> None:
    done = {r["arm"]: r["answer"] for r in results("build") if r["name"] == name}
    first = done.get("full-free") or make(client, "full-free", name, order(name), SCHEMA)
    if not first:
        return
    talk = [*order(name), {"role": "assistant", "content": json.dumps({"parts": first["parts"]}, ensure_ascii=False)}]
    if "full-again" not in done:
        make(client, "full-again", name, [*talk, {"role": "user", "content": SAME.format(name=name)}], AGAIN)
    if "full-look" not in done:
        make(client, "full-look", name, [*talk, {"role": "user", "content": [*pictures(HERE / "work" / "world-full-free", name),
             {"type": "text", "text": "This is what your list looks like when it is built, seen from the side and from the front. " + SAME.format(name=name)}]}], AGAIN)


def run_light(client: ChatClient, name: str) -> None:
    done = {r["arm"] for r in results("build") if r["name"] == name}
    for arm, text in (("light-free", ""), ("light-taught", THINGS[name][0])):
        if arm not in done:
            make(client, arm, name, order(name, text), SCHEMA)


def judge(client: ChatClient) -> None:
    done = {(r["arm"], r["name"]) for r in results("judge")}
    todo = [(r["arm"], r["name"]) for r in results("build") if (r["arm"], r["name"]) not in done]
    random.Random(7).shuffle(todo)  # the judge meets the arms in mixed order

    def ask(pics, text, schema):
        comp = client.chat([{"role": "user", "content": [*pics, {"type": "text", "text": text}]}], max_tokens=300, temperature=0, seed=42, reasoning="off",
                           response_format={"type": "json_schema", "json_schema": {"name": "guess", "strict": True, "schema": schema}})
        return json.loads(comp.content)
    for arm, name in todo:
        pics = pictures(HERE / "work" / f"world-{arm}", name)
        g = ask(pics, "Two views of the same simple 3D model made of basic shapes. What is it meant to be? Say briefly what you see, then give "
                      "your three best guesses, the most likely first, one or two words each.", GUESS)
        rng = random.Random(name)
        options = [name, *rng.sample([n for n in THINGS if n != name], 7)]
        rng.shuffle(options)
        c = ask(pics, f"Two views of the same simple 3D model. Which of these is it? {', '.join(options)}",
                {"type": "object", "additionalProperties": False, "required": ["answer"], "properties": {"answer": {"type": "string", "enum": options}}})
        rank = next((i for i, x in enumerate(g["guesses"], 1) if re.search(THINGS[name][1], x.lower())), None)
        save({"kind": "judge", "arm": arm, "name": name, "rank": rank, "choice": c["answer"], **g})
        print(f"{arm:12s} {name:18s} Platz {rank or '–'} Auswahl {'richtig' if c['answer'] == name else c['answer']} · {', '.join(g['guesses'])}", flush=True)


def report() -> None:
    build_, by = {(r["arm"], r["name"]): r for r in results("build")}, defaultdict(dict)
    for r in results("judge"):
        by[r["arm"]][r["name"]] = r
    for arm, rows in by.items():
        sec = sorted(build_[arm, n]["seconds"] for n in rows)
        print(f"{arm:13s} n {len(rows)}  erste Vermutung {sum(r['rank'] == 1 for r in rows.values())}  unter dreien {sum(bool(r['rank']) for r in rows.values())}  "
              f"aus acht {sum(r['choice'] == n for n, r in rows.items())}  mittlere Zeit {sec[len(sec) // 2]:.0f} s")
    for name in THINGS:
        print(f"{name:18s}", "  ".join(f"{arm}:{by[arm][name]['rank'] or '–'}{'+' if by[arm][name]['choice'] == name else ' '}" for arm in by if name in by[arm]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["full", "light", "judge", "report"])
    phase = ap.parse_args().phase
    if phase == "report":
        return report()
    model, parallel, ctx, job = {"full": (FULL, 2, 12288, run_full), "light": (LIGHT, 4, 8192, run_light), "judge": (JUDGE, 1, 8192, None)}[phase]
    with serve(model, parallel, ctx, phase != "light") as server:
        client = ChatClient(server.base_url, server.api_key, timeout_s=600)
        if phase == "judge":
            judge(client)
        else:
            def safe(name: str) -> None:
                try:
                    job(client, name)
                except Exception as exc:  # noqa: BLE001 - note it, go on with the next object
                    print(f"{name}: Fehler {type(exc).__name__}: {str(exc)[:160]}", flush=True)
            with ThreadPoolExecutor(parallel) as pool:
                list(pool.map(safe, THINGS))
        client.close()


if __name__ == "__main__":
    main()
