"""Message builders for tasks that need generated input (images, long texts)."""

from __future__ import annotations

import base64
import io
import random
from typing import Any, Callable

from PIL import Image

from atelier.pixel import WATER_PALETTE, hex_to_rgba

# A symmetric 16×16 slime with one eye missing: the built-in error for the vision task.
SPRITE_ONE_EYE = [
    "................",
    "................",
    "......KKKK......",
    "....KKLLLLKK....",
    "...KLLLLLLLLK...",
    "..KLLLLLLLLLLK..",
    "..KLLKKLLLLLLK..",
    ".KLLLKWLLLLLLLK.",
    ".KLLLKKLLLLLLLK.",
    ".KBLLLLLLLLLLBK.",
    ".KBBLLLKKLLLBBK.",
    ".KBBBLLLLLLBBBK.",
    ".KDBBBBBBBBBBDK.",
    "..KDDDDDDDDDDK..",
    "...KKKKKKKKKK...",
    "................",
]


def sprite_png(grid: list[str], scale: int = 8) -> bytes:
    img = Image.new("RGBA", (16, 16), (255, 255, 255, 255))
    px = img.load()
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            rgba = hex_to_rgba(WATER_PALETTE.get(ch))
            if rgba[3]:
                px[x, y] = rgba
    img = img.resize((16 * scale, 16 * scale), Image.NEAREST)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def red_square_png() -> bytes:
    img = Image.new("RGB", (32, 32), (255, 255, 255))
    for y in range(8, 24):
        for x in range(8, 24):
            img.putpixel((x, y), (220, 20, 20))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def image_message(text: str, png: bytes) -> dict[str, Any]:
    url = "data:image/png;base64," + base64.b64encode(png).decode()
    return {"role": "user", "content": [
        {"type": "text", "text": text},
        {"type": "image_url", "image_url": {"url": url}},
    ]}


def vision_sprite(task, args: dict[str, Any]) -> list[dict[str, Any]]:
    return [image_message(task.prompt, sprite_png(SPRITE_ONE_EYE))]


_SUBJECTS = ["Die Stadtbibliothek", "Der Gemeinderat", "Das Wetteramt", "Die Fährgesellschaft",
             "Der Imkerverein", "Die Sternwarte", "Das Museum für Uhren", "Die Bäckerinnung",
             "Der Ruderclub", "Die Berufsschule", "Das Gartenamt", "Die Feuerwehr"]
_VERBS = ["meldete", "berichtete", "plante", "verschob", "prüfte", "eröffnete", "beschloss",
          "dokumentierte", "verlängerte", "untersuchte"]
_OBJECTS = ["eine neue Ausstellung über Leuchttürme", "die Reparatur der alten Brücke",
            "längere Öffnungszeiten im Winter", "ein Fest am Hafenbecken",
            "die Zählung der Zugvögel", "einen Kurs über Kartografie",
            "die Sanierung des Marktplatzes", "eine Messreihe zum Grundwasser",
            "den Austausch der Straßenlaternen", "ein Konzert im Kreuzgang"]


def filler_text(n_chars: int, seed: int) -> str:
    rng = random.Random(seed)
    out: list[str] = []
    size = 0
    while size < n_chars:
        s = (f"{rng.choice(_SUBJECTS)} {rng.choice(_VERBS)} am {rng.randint(1, 28)}. "
             f"{rng.choice(['März', 'Mai', 'Juni', 'Oktober', 'November'])} "
             f"{rng.choice(_OBJECTS)}; {rng.randint(3, 400)} Personen nahmen teil. ")
        out.append(s)
        size += len(s)
    return "".join(out)


def needle(task, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Hide a fact in the middle of ~N tokens of filler (about 3.6 characters per token)."""
    tokens = int(args.get("tokens", 8000))
    text = filler_text(int(tokens * 3.6), seed=int(args.get("seed", 7)))
    cut = len(text) // 2
    cut = text.find(". ", cut) + 2
    fact = args["fact"]
    doc = text[:cut] + fact + " " + text[cut:]
    return [{"role": "user", "content": f"<dokument>\n{doc}\n</dokument>\n\n{task.prompt}"}]


def needles(task, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Several facts at fixed shares of ~N tokens of filler (e.g. 0.1, 0.5, 0.9)."""
    tokens = int(args.get("tokens", 16000))
    text = filler_text(int(tokens * 3.6), seed=int(args.get("seed", 11)))
    facts = list(zip(args["facts"], args["positions"]))
    # Insert from the back, so earlier cut points stay valid.
    for fact, share in sorted(facts, key=lambda p: -p[1]):
        cut = text.find(". ", int(len(text) * share))
        cut = len(text) if cut < 0 else cut + 2
        text = text[:cut] + fact + " " + text[cut:]
    return [{"role": "user", "content": f"<dokument>\n{text}\n</dokument>\n\n{task.prompt}"}]


BUILDERS: dict[str, Callable[..., list[dict[str, Any]]]] = {
    "vision_sprite": vision_sprite,
    "needle": needle,
    "needles": needles,
}


def build_messages(task, system_prompt: str) -> list[dict[str, Any]]:
    msgs: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    if task.builder:
        msgs += BUILDERS[task.builder](task, task.builder_args)
    else:
        msgs.append({"role": "user", "content": task.prompt})
    return msgs
