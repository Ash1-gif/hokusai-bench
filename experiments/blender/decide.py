"""Can plain code find the template before any model is asked? No model, no Blender, runs in milliseconds.

  .venv/bin/python experiments/blender/decide.py

The word lists are the ones of the blind judge (blind.WORDS), written before this test and not changed for it.
The code only decides when the ordered noun ends with a known word; otherwise it says "undecided" and a model may choose.
FRESH was written before the first run. An empty list means that nothing in the library fits.
"""

import json
import re
import time

import blind
from blueprint import HERE
from pick import ORDERS

FRESH = {
    "Baue einen schwarzen Ritter mit goldenem Schild.": ["knight"], "Ich hätte gern ein kleines Segelschiff": ["ship"],
    "mach mir einen gelben Schulbus": ["bus"], "Baue eine Lokomotive mit Schornstein.": ["train"],
    "Ein süßes Hausschwein mit Ringelschwanz": ["pig"], "Baue einen griechischen Tempel.": ["temple"],
    "Hexenkessel mit grüner Brühe": ["cauldron"], "Baue einen Rettungshubschrauber.": ["helicopter"],
    "Baue eine alte Kanone auf Holzrädern.": ["cannon"], "ein Klavier für ein Konzert": ["piano"],
    "Baue einen Burger mit doppelt Käse.": ["burger"], "Ich brauche ein Schwert für meinen Helden": ["sword"],
    "Baue eine Katze, die auf einem Sofa sitzt.": ["cat"], "Baue einen Kuchen in Form eines Schlosses.": ["cake"],
    "Baue eine Windmühle neben einer Kirche.": ["windmill"], "Baue einen Pinguin mit Schal.": ["penguin"],
    "Schlüssel für eine Schatztruhe": ["key"], "Baue einen Zaun um eine Burg.": ["fence"],
    "Baue einen Bagger mit großer Schaufel.": ["excavator"], "Baue einen Eimer voll Fische.": ["bucket"],
    "Baue ein Flugzeug mit zwei Propellern.": ["plane"], "Baue eine Raketenabschussrampe.": ["rocket"],
    "Baue einen Schaukelstuhl.": ["sofa", "none"], "Baue einen Briefkasten in Rot.": ["mailbox"],
    "Baue einen Kaktus im Topf.": ["cactus"], "Baue einen Schwertfisch.": ["fish"],
    "Baue eine Festung.": ["castle"], "Baue ein Wildschwein.": ["pig"], "Baue ein Moped.": ["motorcycle"],
    "Baue eine Eule auf einem Ast.": ["owl"],
    "Baue einen Regenschirm.": [], "Baue einen Schneemann.": [], "Baue einen Anker.": [], "Baue eine Leiter.": [],
    "Baue einen Schlittschuh.": [], "Baue eine Schildkröte.": [], "Baue ein Zahnrad.": [], "Baue eine Trompete.": []}
CUT = re.compile(r"\b(mit|auf|in|im|für|neben|um|aus|voll|unter|ohne|vor|hinter|und|die|der|das)\b|,")


def decide(order: str, names: list[str], words: dict[str, str]) -> str | None:
    """Only the ordered thing counts, not what comes after "mit", "auf" and so on. In German the last part of a compound
    names the kind of thing, so a word must stand at the end. The longest word wins."""
    text = CUT.split(re.sub(r"^(baue|mach mir|ich hätte gern|ich brauche)\s+", "", order.lower().strip(" .!")))[0]
    found = [(len(w), n) for n in names for w in words.get(n, "").split("|") for t in re.findall(r"\w+", text)
             if len(w) > 2 and re.fullmatch(rf"\w*(?:{w.lower()})(e|n|en|s|es)?", t)]
    best = {n for size, n in found if size == max(found)[0]}
    return best.pop() if len(best) == 1 else None


def main() -> None:
    names = sorted(json.loads((HERE / "library-claude.json").read_text(encoding="utf-8")))
    print("ohne Wörter:", [n for n in names if n not in blind.WORDS])
    for label, orders in (("36 bekannte", ORDERS), (f"{len(FRESH)} frische", FRESH)):
        right, wrong, undecided, t0 = 0, [], [], time.perf_counter()
        for order, good in orders.items():
            got = decide(order, names, blind.WORDS)
            if got is None:
                undecided.append(order + ("" if good else " [nichts passt]"))
            elif got in good:
                right += 1
            else:
                wrong.append(f"{order} = {got}")
        ms = (time.perf_counter() - t0) * 1000 / len(orders)
        print(f"\n{label}: richtig {right}, falsch {len(wrong)}, unentschieden {len(undecided)}, {ms:.1f} ms pro Auftrag")
        print("  falsch:", "; ".join(wrong)); print("  unentschieden:", "; ".join(undecided))


if __name__ == "__main__":
    main()
