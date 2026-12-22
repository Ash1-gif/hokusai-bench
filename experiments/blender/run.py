"""Blender experiment: local models build 3D scenes over MCP (raw bpy vs. narrow tools, with/without look).

  .venv/bin/python experiments/blender/run.py --models qwen3.6-35b-a3b gemma4-26b-a4b gptoss \
      --tasks snowman chest --benches narrow raw --look on --reps 2

Writes experiments/blender/results.jsonl and per attempt a folder under experiments/blender/work/.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from atelier.client import ChatClient, ChatError
from atelier import memstore
from atelier.config import load_config
from atelier.detect import system
from atelier.runner import ram_need_mb
from atelier.server import LlamaServer

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from grade import GRADERS  # noqa: E402

LLAMA = Path.home() / ".local/share/atelier/llama.cpp/b12977-vulkan/llama-b12977/llama-server"
MODELS = {
    "gptoss": {"path": Path.home() / "llm-bench/models/gptoss/gpt-oss-20b-MXFP4.gguf"},
    "qwen3.6-35b-a3b": {"path": Path.home() / "llm-bench/models/qwen3.6-35b-a3b/Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf"},
    "qwen3.6-35b-a3b-iq4_xs": {
        "path": Path.home() / "llm-bench/models/qwen3.6-35b-a3b-ud-iq4_xs/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf"},
    "gemma4-26b-a4b": {"path": Path.home() / "llm-bench/models/gemma4-26b-a4b/gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf",
                       "mmproj": Path.home() / "llm-bench/models/gemma4-26b-a4b/mmproj-BF16.gguf"},
    # Only for blueprint.py: it loads with the core's flags, which keep the n-gram table on the SSD.
    "qwen4-35b-a3b-iq2_s": {
        "path": Path.home() / "llm-bench/models/qwen4-35b-a3b-ud-iq2_s/Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf"},
    # Light mode candidates (16 GB laptops)
    "phi-4-mini": {"path": Path.home() / "llm-bench/models/phi-4-mini/Phi-4-mini-instruct-Q4_K_M.gguf"},
    "qwen3-4b": {"path": Path.home() / "llm-bench/models/qwen3-4b/Qwen3-4B-Q4_K_M.gguf"},
    "qwen3.5-9b": {"path": Path.home() / "llm-bench/models/qwen3.5-9b/Qwen3.5-9B-Q4_K_M.gguf"},
    "lfm2.5-8b-a1b": {"path": Path.home() / "llm-bench/models/lfm2.5-8b-a1b/LFM2.5-8B-A1B-UD-Q4_K_M.gguf"},
    "qwen3-vl-8b": {"path": Path.home() / "llm-bench/models/jury-qwen3-vl-8b/Qwen3VL-8B-Instruct-Q4_K_M.gguf",
                    "mmproj": Path.home() / "llm-bench/models/jury-qwen3-vl-8b/mmproj-Qwen3VL-8B-Instruct-F16.gguf"},
}
COMMON = ("Koordinaten: Meter, Boden ist z = 0, -y zeigt nach vorn zur Kamera, +z nach oben. "
          "Nichts darf schweben: jedes Teil steht auf dem Boden oder berührt ein anderes Teil.")
LOOK = " Prüfe dein Werk mit look (Bild und Objektliste) und korrigiere Fehler, bevor du abgibst."
TASKS = {
    "snowman": ("Baue in Blender einen Schneemann: drei weiße Kugeln übereinander, unten die größte, die unterste "
                "steht auf dem Boden. Am Kopf vorn zwei schwarze Augen und eine orange Karottennase, die nach vorn "
                "(-y) zeigt. Dazu mindestens ein weiteres Detail: Hut, Knöpfe, Arme oder Schal."),
    "chest": ("Baue in Blender eine Schatztruhe aus Holz (braun) mit offenem Deckel. Der Körper ist breiter als hoch "
              "und innen hohl (ausgehöhlt). Der Deckel ist hinten angeschlagen und aufgeklappt. Vorn (-y) sitzt "
              "ein goldenes Schloss. Die Truhe steht auf dem Boden."),
    # Test tasks (grade.TEST_TASKS): never tune prompts or tools on these.
    "table": ("Baue in Blender einen Tisch mit vier Stühlen. Der Tisch ist etwa 0,75 m hoch und hat vier Beine. An "
              "jeder der vier Seiten steht ein Stuhl mit Sitz in etwa 0,45 m Höhe und einer Lehne auf der vom Tisch "
              "abgewandten Seite. Die Stühle berühren den Tisch nicht. Jedes Teil bleibt ein eigenes Objekt."),
    "lighthouse": ("Baue in Blender einen Leuchtturm: ein runder Turm, mindestens dreimal so hoch wie breit, aus "
                   "mindestens vier abwechselnd roten und weißen Abschnitten. Oben ragt eine flache runde Galerie über "
                   "den Turm hinaus, darauf sitzt eine gelbe Lampe und darüber ein Dach. Unten vorn (-y) ist eine Tür. "
                   "Jedes Teil bleibt ein eigenes Objekt."),
    "wheelbarrow": ("Baue in Blender eine Schubkarre: eine oben offene Wanne über dem Boden, vorn (-y) in der Mitte "
                    "genau ein aufrechtes Rad, hinten zwei Stützen bis zum Boden und zwei lange Griffe, die nach hinten "
                    "(+y) über die Wanne hinausragen. Alle Teile hängen zusammen. Jedes Teil bleibt ein eigenes "
                    "Objekt."),
}
BENCH = {
    "raw": "Du arbeitest mit run_bpy: Du schreibst Python-Code mit bpy, der in Blender ausgeführt wird.",
    "narrow": "Du arbeitest mit Grundformen-Werkzeugen (add_shape, transform, set_color, boolean, parent, delete).",
}
PLACE = " Mit place setzt du ein Teil berührend an ein anderes, statt Koordinaten auszurechnen."
NUDGE = "Du hast noch nicht mit submit_work abgegeben. Baue die Szene mit den Werkzeugen und rufe dann submit_work auf."


CTX = 32768
BLENDER_MB = 1024  # headless Blender plus MCP server, on top of the model


def ram_gap_mb(m: dict) -> tuple[float, float]:
    """(needed, available) MB for the model plus Blender. Same estimate as `bench run`."""
    model = {"path": str(m["path"]), "file_size": m["path"].stat().st_size, "mmproj": str(m["mmproj"]) if "mmproj" in m else None}
    return ram_need_mb(model, "mmproj" in m, load_config(), CTX) + BLENDER_MB, system.mem_available_mb() or 0


def tool_schema(t) -> dict:
    return {"type": "function", "function": {"name": t.name, "description": t.description or "",
                                             "parameters": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None)}}


async def attempt(client: ChatClient, vision: bool, task: str, bench: str, look: bool, work: Path, seed: int,
                  size_param: str = "size", place: str = "off", max_steps: int = 25, timeout_s: float = 600) -> dict:
    args = [str(HERE / "blender_mcp.py"), "--workdir", str(work), "--bench", bench, "--size-param", size_param] + ["--place", place] + ([] if look else ["--no-look"])
    params = StdioServerParameters(command=sys.executable, args=args)
    prompt = f"{TASKS[task]}\n\n{BENCH[bench]}{PLACE if place != 'off' else ''} {COMMON}{LOOK if look else ''} Am Ende rufst du submit_work auf."
    msgs: list[dict] = [{"role": "user", "content": prompt}]
    stats = {"turns": 0, "calls": 0, "errors": 0, "looks": 0, "nudges": 0, "submitted": False, "tokens": 0,
             "stopped": None}
    trace = []
    deadline = time.perf_counter() + timeout_s
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = [tool_schema(t) for t in (await session.list_tools()).tools]
            for turn in range(1, max_steps + 1):
                if time.perf_counter() > deadline:
                    stats["stopped"] = "timeout"
                    break
                stats["turns"] = turn
                try:
                    comp = client.chat(msgs, tools=tools, max_tokens=4096, temperature=0.6, seed=seed + turn,
                                       reasoning="off", deadline=deadline)
                except ChatError as exc:
                    stats["errors"] += 1
                    trace.append({"turn": turn, "chat_error": str(exc)[:300]})
                    msgs.append({"role": "user", "content": "Dein letzter Aufruf war nicht lesbar. Versuche es kürzer."})
                    continue
                except Exception as exc:  # noqa: BLE001 - timeout and the like
                    stats["stopped"] = type(exc).__name__
                    break
                stats["tokens"] += comp.output_tokens or 0
                if not comp.tool_calls:
                    if stats["nudges"] >= 2:
                        stats["stopped"] = "no_tools"
                        break
                    stats["nudges"] += 1
                    msgs.append(comp.message())
                    msgs.append({"role": "user", "content": NUDGE})
                    continue
                msgs.append(comp.message())
                images: list[str] = []
                for call in comp.tool_calls:
                    name, raw = call["function"]["name"], call["function"]["arguments"]
                    stats["calls"] += 1
                    try:
                        a = json.loads(raw or "{}")
                        out = await session.call_tool(name, a)
                        texts = []
                        for item in out.content or []:
                            if item.type == "text":
                                texts.append(item.text)
                            elif item.type == "image":
                                images.append(item.data)
                        text = "\n".join(texts) or "{}"
                        if getattr(out, "is_error", getattr(out, "isError", False)) or '"error"' in text[:200]:
                            stats["errors"] += 1
                    except Exception as exc:  # noqa: BLE001
                        text = json.dumps({"error": str(exc)[:300]})
                        stats["errors"] += 1
                    if name == "look":
                        stats["looks"] += 1
                    if name == "submit_work" and '"ok": true' in text:
                        stats["submitted"] = True
                    trace.append({"turn": turn, "tool": name, "args": raw[:1500], "result": text[:600]})
                    msgs.append({"role": "tool", "tool_call_id": call["id"], "content": text})
                if stats["submitted"]:
                    break
                if images and vision:
                    msgs.append({"role": "user", "content": [
                        {"type": "text", "text": "Render von look():"},
                        *({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{d}"}} for d in images)]})
            else:
                stats["stopped"] = "max_steps"
            if not stats["submitted"]:
                # Grade what is there, but mark it: not submitted.
                await session.call_tool("submit_work", {"title": "(nicht abgegeben)"})
    # Tracebacks name this folder: keep user names and paths out of the saved logs.
    log = json.dumps(trace, ensure_ascii=False, indent=1).replace(str(HERE), "experiments/blender")
    (work / "trace.json").write_text(log, encoding="utf-8")
    scene = json.loads((work / "scene.json").read_text(encoding="utf-8"))
    score, notes = GRADERS[task](scene["objects"])
    return {**stats, "score": score, "notes": notes, "objects": len(scene["objects"])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3.6-35b-a3b", "gemma4-26b-a4b", "gptoss"])
    ap.add_argument("--tasks", nargs="+", default=["snowman", "chest"])
    ap.add_argument("--benches", nargs="+", default=["narrow", "raw"])
    ap.add_argument("--look", nargs="+", default=["on"], choices=["on", "off"])
    ap.add_argument("--size-params", nargs="+", default=["size"], choices=["size", "diameter", "radius"])
    ap.add_argument("--place", nargs="+", default=["off"], choices=["on", "off", "v2"])
    ap.add_argument("--reps", type=int, default=2)
    a = ap.parse_args()
    out = HERE / "results.jsonl"
    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["model"], r["task"], r["bench"], r["look"], r["seed"], r.get("size_param", "size"), r.get("place", "off")))
    for name in a.models:
        m = MODELS[name]
        vision = "mmproj" in m
        need, avail = ram_gap_mb(m)
        if need > avail:
            print(f"{name}: übersprungen, zu wenig freier Speicher ({avail / 1024:.1f} GB frei, "
                  f"etwa {need / 1024:.1f} GB nötig)", flush=True)
            continue
        # --cache-ram 0 as in the benchmark: llama-server's default prompt cache may grow to 8 GB.
        srv = ["-m", str(m["path"]), "-ngl", "999", "-fa", "on", "-c", str(CTX), "-np", "1", "--no-webui", "--jinja",
               "--cache-ram", "0"]
        if vision:
            srv += ["--mmproj", str(m["mmproj"])]
        with LlamaServer(str(LLAMA), srv, HERE / f"server-{name}.log") as server:
            memstore.record({"path": str(m["path"]), "file_size": m["path"].stat().st_size}, CTX,
                            server.memory_report())
            client = ChatClient(server.base_url, server.api_key, timeout_s=600)
            for task, bench, look, size_param, place, rep in itertools.product(
                    a.tasks, a.benches, a.look, a.size_params, a.place, range(a.reps)):
                if bench == "raw" and (size_param != "size" or place != "off"):
                    continue  # raw has only run_bpy
                seed = 42 + rep
                if (name, task, bench, look, seed, size_param, place) in done:
                    continue
                suffix = ("" if size_param == "size" else f"-{size_param}") + {"off": "", "on": "-place", "v2": "-place2"}[place]
                work = HERE / "work" / f"{name}-{task}-{bench}-look{look}{suffix}-{seed}"
                t0 = time.perf_counter()
                try:
                    res = asyncio.run(attempt(client, vision, task, bench, look == "on", work, seed, size_param,
                                              place))
                except BaseException as exc:  # noqa: BLE001 - record, go on
                    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
                        exc = exc.exceptions[0]
                    if isinstance(exc, KeyboardInterrupt):
                        raise
                    res = {"score": 0.0, "notes": [f"Fehler: {type(exc).__name__}: {str(exc)[:200]}"], "error": True}
                rec = {"model": name, "task": task, "bench": bench, "look": look, "seed": seed,
                       "size_param": size_param, "place": place, "vision": vision, "seconds": round(time.perf_counter() - t0, 1),
                       **res, "work": str(work.relative_to(HERE))}
                with open(out, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"{name:16s} {task:8s} {bench:6s} look {look:3s} {size_param:8s} place {place:3s} seed {seed}: "
                      f"{rec['score']:5.1f} sub {res.get('submitted')} turns {res.get('turns')} "
                      f"err {res.get('errors')} looks {res.get('looks')} {rec['seconds']} s · "
                      f"{'; '.join(res['notes'])[:140]}", flush=True)
            client.close()
        time.sleep(20)


if __name__ == "__main__":
    main()
