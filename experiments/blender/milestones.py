"""Labelled overview pictures of the milestones, made from the stored renders. Writes docs/meilensteine-euler/.

  .venv/bin/python experiments/blender/milestones.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "docs" / "meilensteine-euler"
S, PAD, INK, SOFT, BLUE = 300, 40, "#1c2430", "#667085", "#1d3f72"
EIGHT = {"snowman": "Schneemann", "chest": "Truhe", "lamp": "Stehlampe", "tree": "Baum", "house": "Haus", "car": "Auto",
         "mug": "Tasse", "well": "Brunnen"}
TWELVE = {"coach": "Reisebus", "swan": "Schwan", "doublebed": "Doppelbett", "chapel": "Kapelle", "stopsign": "Stoppschild",
          "winebottle": "Weinflasche", "armchair": "Sessel", "dagger": "Dolch", "weddingcake": "Hochzeitstorte",
          "sunflower": "Sonnenblume", "oven": "Backofen", "spaceship": "Raumschiff"}
Q4, VL = "qwen4-35b-a3b-iq2_s-{}-blueprint7-en-42", "qwen3-vl-8b-{}-blueprint7-en-"
TEMPLATES = {"bed": "Bett", "sofa": "Sofa", "train": "Dampflok", "cake": "Torte", "stove": "Küchenherd", "castle": "Burg",
             "windmill": "Windmühle", "cactus": "Kaktus", "duck": "Ente", "rocket": "Rakete", "church": "Kirche",
             "cannon": "Kanone"}
# file name, title, subtitle, columns, rows of (label, folder pattern, {task: German name})
SHEETS = [
    ("01-erster-stand-4b", "Der Anfang: kleines Modell ohne Hilfe", "Qwen3-4B, je ein Satz oder eine kurze Beschreibung, erster Durchgang",
     4, [("", "qwen3-4b-{}-blueprint4-42", EIGHT)]),
    ("02-full-qwen4", "Euler Full: ein kurzer Auftrag, ein 3D-Objekt", "Qwen4 35B lokal auf einem Laptop mit 32 GB, etwa 33 Sekunden pro Objekt, erster Durchgang",
     4, [("", Q4, EIGHT)]),
    ("03-vorlagen", "Die Vorlagen-Sammlung wächst", "Auswahl aus 43 Vorlagen, gebaut von Qwen4, geprüft von einem zweiten Modell",
     4, [("", Q4, TEMPLATES)]),
    ("04-light-vorher-nachher", "Euler Light: dasselbe kleine Modell, ohne und mit Vorlage",
     "Qwen3-VL-8B, 6,1 GB Speicher mit Blender (gemessen auf dem 32-GB-Laptop), erster Durchgang",
     6, [("ohne Vorlage", VL + "ex3-42", TWELVE), ("mit Vorlage", VL + "lib43n-42", TWELVE)]),
]


def font(size: int) -> ImageFont.FreeTypeFont:
    for p in ("/usr/share/fonts/google-noto-vf/NotoSans[wght].ttf", "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def sheet(title: str, sub: str, cols: int, rows: list) -> Image.Image | None:
    tiles = []  # (row label or None, [(name, picture)])
    names = rows[0][2]
    for start in range(0, len(names), cols):
        for label, pattern, _ in rows:
            line = []
            for task in list(names)[start:start + cols]:
                f = HERE / "work" / pattern.format(task) / "final-iso.png"
                if not f.exists():
                    return None  # run not finished yet
                line.append((names[task], Image.open(f).convert("RGBA").resize((S, S), Image.LANCZOS)))
            tiles.append((label, line))
    head, cell = 150, S + 44
    c = Image.new("RGB", (cols * S + 2 * PAD, head + sum(cell + (34 if t[0] else 0) for t in tiles) + PAD), "white")
    d = ImageDraw.Draw(c)
    d.text((PAD, 34), title, fill=INK, font=font(38))
    d.text((PAD, 92), sub, fill=SOFT, font=font(21))
    y = head
    for label, line in tiles:
        if label:
            d.text((PAD, y), label, fill=BLUE, font=font(23))
            y += 34
        for x, (name, im) in enumerate(line):
            c.paste(im, (PAD + x * S, y), im)
            d.text((PAD + x * S + S // 2, y + S + 4), name, fill=INK, font=font(21), anchor="ma")
        y += cell
    return c


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, *rest in SHEETS:
        im = sheet(*rest)
        if im:
            im.save(OUT / f"{name}.png", optimize=True)
        print(name, "gespeichert" if im else "wartet auf Bilder")


if __name__ == "__main__":
    main()
