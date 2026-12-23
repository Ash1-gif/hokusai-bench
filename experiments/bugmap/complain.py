"""One everyday complaint per bug. The model sees only the thing, what came out and what should have come out, never the code."""
import json
import sys
from pathlib import Path

import models

OUT = Path(sys.argv[1])
bugs = json.loads((OUT / "bugs.json").read_text())
seen, keep = set(), []
for b in bugs:
    if (b["file"], b["line"], b["col"]) not in seen:
        seen.add((b["file"], b["line"], b["col"]))
        keep.append(b)


def text(v: dict) -> str:
    return "\n".join(f"{k}: " + ("\n" + "\n".join(x) if isinstance(x, list) else str(x)) for k, x in v.items())


done = json.loads((OUT / "sentences.json").read_text()) if (OUT / "sentences.json").exists() else {}
with models.serve("qwen3.5-9b", 8192, OUT) as m:
    for b in keep:
        if str(b["id"]) in done:
            b["sentence"] = done[str(b["id"])]
            continue
        b["sentence"] = m.ask("Du benutzt eine App und bist kein Programmierer.\n\n"
                              f"Was du ansiehst: {b['about']}\nEingabe: {b['input'][:900]}\n\nSo sieht es aus:\n{text(b['wrong'])}\n\nSo müsste es sein:\n{text(b['right'])}\n\n"
                              "Schreibe die Beschwerde, die du dem Entwickler schickst: ein bis zwei kurze Sätze in Alltagsdeutsch. Sage, was nicht stimmt und was du erwartet hast. "
                              "Vermute keine Ursache im Programm.", 120)
        done[str(b["id"])] = b["sentence"]
        (OUT / "sentences.json").write_text(json.dumps(done, ensure_ascii=False))
        print(b["id"], "|", b["name"], "|", b["sentence"], flush=True)
(OUT / "cases.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1))
print(len(keep))
