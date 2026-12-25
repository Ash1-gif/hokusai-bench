"""Starting point of an order: which template is the same kind of thing? Plain words, no model needed."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path

CUT = re.compile(r"\b(mit|auf|in|im|für|neben|um|aus|voll|unter|ohne|vor|hinter|und|die|der|das|"
                 r"with|on|for|next|from|near|under|and|that|made|of|inside)\b|,")
ASKS = re.compile(r"^(bitte |please )?(baue?|build|make|create|model|mach|erstelle?|i want|i need|i would like|ich hätte gern|ich brauche)( mir| me)?\s+")


@cache
def templates() -> dict[str, dict]:
    return json.loads(Path(__file__).with_name("templates.json").read_text(encoding="utf-8"))


def find(order: str) -> str | None:
    """Only the ordered thing counts, not what comes after "with", "on" and so on. Its last word names the kind: a cat house
    is a house. German compounds end with the kind as well. Two equally good answers count as none."""
    text = CUT.split(ASKS.sub("", order.lower().strip(" .!?\n")), maxsplit=1)[0].strip()
    text = re.sub(r"\s+(please|bitte)$", "", text)
    hits: dict[str, int] = {}
    for name, t in templates().items():
        found = [len(w) for w in t["en"].split("|") if re.search(rf"\b{w}(s|es)?$", text)]
        found += [len(w) for w in t["de"].split("|") if re.search(rf"{w}(e|n|en|s|es)?$", text)]
        if found:
            hits[name] = max(found)
    best = [n for n, size in hits.items() if size == max(hits.values())]
    return best[0] if len(best) == 1 else None
