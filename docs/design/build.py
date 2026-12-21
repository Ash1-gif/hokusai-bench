"""Fill the design draft with real results and renders: writes docs/design/entwurf.html (one offline file).

  .venv/bin/python docs/design/build.py
"""

import base64
import io
import json
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
BL = HERE.parents[1] / "experiments" / "blender"
NAMES = {"snowman": "Snowman", "chest": "Treasure chest"}
LABELS = {"gemma4-26b-a4b": "gemma4 26B", "gptoss": "gpt-oss 20B", "qwen3.6-35b-a3b": "Qwen3.6 35B"}
ROWS = [("gemma4-26b-a4b", "Writes Blender code", ("raw", "size", "off")),
        ("gemma4-26b-a4b", "Tools with diameter and place", ("narrow", "diameter", "on")),
        ("gemma4-26b-a4b", "Tools with diameter", ("narrow", "diameter", "off")),
        ("gemma4-26b-a4b", "Tools with radius", ("narrow", "radius", "off")),
        ("gemma4-26b-a4b", "Tools with size", ("narrow", "size", "off")),
        ("gptoss", "Writes Blender code", ("raw", "size", "off")),
        ("gptoss", "Tools with size", ("narrow", "size", "off"))]
WORKS = [("gemma4-26b-a4b-chest-narrow-lookon-42", "Hollow body, open lid, golden lock"),
         ("gemma4-26b-a4b-snowman-raw-lookon-42", "Clean build, nothing floats"),
         ("qwen3.6-35b-a3b-snowman-narrow-lookon-42", "Head floats above the body"),
         ("gemma4-26b-a4b-snowman-narrow-lookon-42", "All three balls float"),
         ("gptoss-snowman-narrow-lookon-42", "Not submitted, graded as it stood"),
         ("gptoss-chest-raw-lookon-43", "No lid, no lock")]


def main() -> None:
    rows = [json.loads(x) for x in (BL / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    by_work = {r["work"].split("/")[-1]: r for r in rows}

    works = []
    for name, note in WORKS:
        buf = io.BytesIO()
        img = Image.open(BL / "work" / name / "final-iso.png").convert("RGBA")
        box = img.getbbox()  # transparent ground: crop to the object and centre it with even margins
        obj = img.crop(box)
        side = round(max(obj.size) * 1.22)
        tile = Image.new("RGBA", (side, side))
        tile.paste(obj, ((side - obj.width) // 2, (side - obj.height) // 2))
        tile.resize((520, 520), Image.LANCZOS).save(buf, "WEBP", quality=86)
        r = by_work[name]
        works.append({"src": "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode(),
                      "t": NAMES[r["task"]], "m": LABELS[r["model"]], "s": round(r["score"]), "n": note,
                      "sec": round(r["seconds"]), "o": r["objects"]})

    table = []
    for model, tools, want in ROWS:
        mine = [r for r in rows if r["model"] == model and r["bench"] == want[0]
                and r.get("size_param", "size") == want[1] and r.get("place", "off") == want[2]]
        if mine:
            by_task = {t: [r["score"] for r in mine if r["task"] == t] or None for t in NAMES}
            table.append({"m": LABELS[model], "t": tools, "s": by_task["snowman"], "c": by_task["chest"],
                          "sec": round(sum(r["seconds"] for r in mine) / len(mine))})
    # Ranking: per model its best way of working that has both tasks; one attempt is no rank.
    def avg(v: list[float]) -> float:
        return sum(v) / len(v)

    rank = []
    for model, label in LABELS.items():
        ways = [{"t": x["t"], "s": round(avg(x["s"])), "c": round(avg(x["c"])), "v": round((avg(x["s"]) + avg(x["c"])) / 2),
                 "sec": x["sec"], "n": len(x["s"]) + len(x["c"])} for x in table if x["m"] == label and x["s"] and x["c"]]
        ways.sort(key=lambda w: -w["v"])
        img = next(w["src"] for w in works if w["m"] == label)
        rank.append({"m": label, "img": img, "ways": ways})
    rank.sort(key=lambda r: -(r["ways"][0]["v"] if r["ways"] else -1))
    html = (HERE / "entwurf.src.html").read_text(encoding="utf-8")
    html = html.replace("__DATA__", json.dumps({"works": works, "rows": table, "rank": rank}, ensure_ascii=False))
    (HERE / "entwurf.html").write_text(html, encoding="utf-8")
    for t in table:
        print(t)


if __name__ == "__main__":
    main()
