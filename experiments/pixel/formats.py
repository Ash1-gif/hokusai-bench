"""Pixel experiment: why do local models fail at drawing a pixel grid, and which output format helps?

Variants (same motif, palette and grader as pixel.water_monster v2):
  dense     current prompt, one character per pixel without spaces (baseline)
  spaced    one space between pixels, so every pixel is exactly one token
  half      only the left 8 columns (spaced), mirrored by us: symmetry is free, half the counting
  grammar   dense, but llama.cpp GBNF forces exactly 16 rows x 16 palette characters
  think     dense with reasoning on

Run:  .venv/bin/python experiments/pixel/formats.py [--models gptoss qwen3.6-35b-a3b] [--reps 3]
Writes experiments/pixel/formats.jsonl (one line per attempt) and PNGs into experiments/pixel/png/.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from atelier import pixel
from atelier.client import ChatClient
from atelier.server import LlamaServer

HERE = Path(__file__).parent
LLAMA = Path.home() / ".local/share/atelier/llama.cpp/b12977-vulkan/llama-b12977/llama-server"
MODELS = {
    "gptoss": Path.home() / "llm-bench/models/gptoss/gpt-oss-20b-MXFP4.gguf",
    "qwen3.6-35b-a3b": Path.home() / "llm-bench/models/qwen3.6-35b-a3b/Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf",
    "gemma4-26b-a4b": Path.home() / "llm-bench/models/gemma4-26b-a4b/gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf",
}
PALETTE_TEXT = """. = transparent
K = Umriss (dunkel)
D = Dunkelblau
B = Blau
L = Hellblau
C = Cyan
W = Weiß
R = Rot"""
RULES = """- Das Monster ist links-rechts symmetrisch.
- Das Monster hat einen geschlossenen Umriss aus K.
- Keine einzelnen Streupixel."""

PROMPTS = {
    "dense": f"""Zeichne ein niedliches Wassermonster als Pixel-Art im Raster 16×16.
Verwende ausschließlich diese Zeichen (Palette):
{PALETTE_TEXT}

Regeln:
- Genau 16 Zeilen mit je genau 16 Zeichen, ohne Leerzeichen.
{RULES}

Gib das Raster in genau einem Codeblock (```) aus.""",
    "spaced": f"""Zeichne ein niedliches Wassermonster als Pixel-Art im Raster 16×16.
Verwende ausschließlich diese Zeichen (Palette):
{PALETTE_TEXT}

Regeln:
- Genau 16 Zeilen mit je genau 16 Zeichen.
- Trenne die Zeichen einer Zeile durch genau ein Leerzeichen, zum Beispiel: . . . K B B B B B B B B K . . .
{RULES}

Gib das Raster in genau einem Codeblock (```) aus.""",
    "half": f"""Zeichne ein niedliches Wassermonster als Pixel-Art im Raster 16×16.
Das Bild ist links-rechts symmetrisch. Du zeichnest darum nur die LINKE Hälfte: 16 Zeilen mit je 8 Zeichen.
Die rechte Hälfte entsteht automatisch als Spiegelbild. Spalte 8 ist die Mitte des Monsters.
Verwende ausschließlich diese Zeichen (Palette):
{PALETTE_TEXT}

Regeln:
- Genau 16 Zeilen mit je genau 8 Zeichen.
- Trenne die Zeichen einer Zeile durch genau ein Leerzeichen, zum Beispiel: . . . K B B B B
- Das Monster hat einen geschlossenen Umriss aus K.
- Keine einzelnen Streupixel.

Gib die linke Hälfte in genau einem Codeblock (```) aus.""",
}
PROMPTS["grammar"] = PROMPTS["dense"]
PROMPTS["think"] = PROMPTS["dense"]

CELL = "[.KDBLCWR]"
GRAMMAR = f'root ::= "```\\n" row{{16}} "```"\nrow ::= {CELL}{{16}} "\\n"\n'


def to_grid(variant: str, content: str, palette: dict) -> list[str] | None:
    if variant == "half":
        left = pixel.extract_grid(content, 8, palette)
        if not left:
            return None
        return [row + row[::-1] for row in left]  # no padding: a wrong row length stays visible
    return pixel.extract_grid(content, 16, palette)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3.6-35b-a3b", "gptoss"])
    ap.add_argument("--variants", nargs="+", default=["dense", "spaced", "half", "grammar", "think"])
    ap.add_argument("--reps", type=int, default=3)
    args = ap.parse_args()
    palette = pixel.get_palette(None)
    out = HERE / "formats.jsonl"
    (HERE / "png").mkdir(exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["model"], r["variant"], r["seed"]))
    for name in args.models:
        srv_args = ["-m", str(MODELS[name]), "-ngl", "999", "-fa", "on", "-c", "16384", "-np", "1",
                    "--no-webui", "--jinja"]
        with LlamaServer(str(LLAMA), srv_args, HERE / f"server-{name}.log") as srv:
            client = ChatClient(srv.base_url, srv.api_key, timeout_s=900)
            client.chat([{"role": "user", "content": "Hallo"}], max_tokens=8, reasoning="off")  # warm-up
            for variant in args.variants:
                for rep in range(args.reps):
                    seed = 42 + rep
                    if (name, variant, seed) in done:
                        continue
                    think = variant == "think"
                    extra = {"grammar": GRAMMAR} if variant == "grammar" else None
                    t0 = time.perf_counter()
                    try:
                        res = client.chat([{"role": "user", "content": PROMPTS[variant]}],
                                          max_tokens=12000 if think else 2048, temperature=0.6, seed=seed,
                                          reasoning="on" if think else "off", extra=extra,
                                          deadline=time.perf_counter() + (900 if think else 300))
                        content, err = res.content, None
                        tokens, reasoning_tokens = res.output_tokens, res.reasoning_tokens
                    except Exception as exc:  # noqa: BLE001 - record and go on
                        content, err, tokens, reasoning_tokens = "", str(exc)[:200], None, None
                    grid = to_grid(variant, content, palette)
                    g = pixel.grade_grid(grid, 16, 16, palette, outline="K", symmetric=True)
                    row_lens = sorted({len(r) for r in grid}) if grid else None
                    png = None
                    if grid:
                        png = f"png/{name}-{variant}-{seed}.png"
                        (HERE / png).write_bytes(pixel.render(pixel.normalize(grid, 16, 16), palette, scale=8))
                    rec = {"model": name, "variant": variant, "seed": seed, "score": round(g.score, 1),
                           "parts": g.parts, "summary": g.summary(), "row_lens": row_lens,
                           "rows": len(grid) if grid else 0, "colors": len({c for r in grid for c in r} - {"."})
                           if grid else 0, "seconds": round(time.perf_counter() - t0, 1), "tokens": tokens,
                           "reasoning_tokens": reasoning_tokens, "error": err, "png": png, "grid": grid,
                           "content": content[-3000:]}
                    with open(out, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    print(f"{name:18s} {variant:8s} seed {seed}: {rec['score']:5.1f}  rows {rec['rows']} "
                          f"lens {row_lens}  {rec['seconds']} s  {err or ''}", flush=True)
            client.close()
        time.sleep(20)  # protocol: pause between models


if __name__ == "__main__":
    main()
