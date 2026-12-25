"""The same task with other numbers. Attempt 1 is the task as written in its file, attempts 2 and 3 are variants.

Repeating one task three times only shows whether a model repeats itself. Three variants show whether it can do the
task. The solution is computed, never written by hand, and a variant number always gives the same task on every PC.
"""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any, Callable

DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]
NTH = {8: "achte", 9: "neunte", 10: "zehnte"}


def smithy(week: int = 7, saturday: int = 4, start: int = 2, date: int = 3, order: int = 60, nth: int = 10) -> dict[str, Any]:
    made = good = 0
    day, weekday = date, start
    while True:
        for _ in range(0 if weekday == 6 else saturday if weekday == 5 else week):
            made += 1
            good += made % nth != 0
            if good == order:
                return {"expected": [day, made], "prompt": f"""
Ein Schmied fertigt Schwerter: montags bis freitags je {week} Stück, samstags {saturday} Stück, sonntags keines.
Er beginnt am {DAYS[start]}, dem {date}. des Monats, mit einer Bestellung über {order} fehlerfreie Schwerter.
Jedes {NTH[nth]} Schwert, das er schmiedet (das {nth}., {2 * nth}., {3 * nth}. usw.), ist fehlerhaft und zählt nicht zur Bestellung.
Sobald die Bestellung erfüllt ist, hört er sofort auf.
An welchem Tag des Monats wird er fertig, und wie viele Schwerter hat er dann insgesamt geschmiedet
(fehlerhafte mitgezählt)?
Schreibe zum Schluss genau eine Zeile im Format:
ANTWORT: <Tag des Monats>, <Anzahl Schwerter insgesamt>
"""}
        day, weekday = day + 1, (weekday + 1) % 7


def alchemy(potions: int = 4, leaves: int = 20, crystals: int = 11) -> dict[str, Any]:
    kettles, left, stones = 0, leaves, crystals
    while left >= 3 and stones >= (need := 2 + ((kettles + 1) % 3 == 0)):
        kettles, left, stones = kettles + 1, left - 3, stones - need
    return {"expected": [kettles * potions, left, stones], "prompt": f"""
Eine Alchemistin braut Tränke in Kesseln. Ein Kessel braucht 3 Moosblätter und 2 Kristalle und ergibt {potions} Tränke.
Jeder dritte Kessel (also der 3., der 6., der 9. …) braucht zusätzlich einen Kristall.
Sie hat {leaves} Moosblätter und {crystals} Kristalle und braut nur ganze Kessel, so viele wie möglich.
Wie viele Tränke bekommt sie, wie viele Moosblätter und wie viele Kristalle bleiben übrig?
Schreibe zum Schluss genau eine Zeile im Format:
ANTWORT: <Tränke>, <Moosblätter übrig>, <Kristalle übrig>
"""}


def shop(gold: int = 120, count: int = 3, potion: int = 18, sword: int = 45, percent: int = 15, shield: int = 12) -> dict[str, Any]:
    total = count * potion + sword
    discount = -(-total * percent // 100)  # rounded up to whole gold
    return {"expected": [gold - total + discount + shield], "prompt": f"""
Eine Heldin hat {gold} Goldstücke. Sie kauft {count} Heiltränke zu je {potion} Gold und ein Schwert für {sword} Gold.
Der Händler gibt auf den gesamten Einkauf {percent} % Rabatt; der Rabatt wird auf ganze Goldstücke aufgerundet. Danach verkauft sie einen alten Schild für {shield} Gold an den Händler.
Wie viele Goldstücke hat sie am Ende?
Schreibe zum Schluss genau eine Zeile im Format:
ANTWORT: <Zahl>
"""}


def type_damage(fire: int = 40, water: int = 30) -> dict[str, Any]:
    return {"expected": [fire // 2, water * 2], "prompt": f"""
In einem Monsterspiel gilt für Angriffe:
- Feuer gegen Wasser: Der Schaden wird halbiert.
- Wasser gegen Feuer: Der Schaden wird verdoppelt.
- Alle anderen Kombinationen: normaler Schaden.

Ein Feuermonster greift ein Wassermonster mit Grundschaden {fire} an.
Danach greift das Wassermonster das Feuermonster mit Grundschaden {water} an.

Wie viel Schaden richtet jeder der beiden Angriffe an?
Schreibe zum Schluss genau eine Zeile im Format:
ANTWORT: <Schaden Feuer gegen Wasser>/<Schaden Wasser gegen Feuer>
"""}


# task id: (template, random numbers for it)
MAKERS: dict[str, tuple[Callable[..., dict[str, Any]], Callable[[random.Random], dict[str, int]]]] = {
    "logic.smithy": (smithy, lambda r: {"week": r.randint(6, 9), "saturday": r.randint(3, 5), "start": r.randint(0, 4), "date": r.randint(2, 6),
                                        "order": r.randint(45, 65), "nth": r.choice([8, 9, 10])}),
    "logic.alchemy": (alchemy, lambda r: {"potions": r.randint(3, 6), "leaves": r.randint(17, 29), "crystals": r.randint(9, 17)}),
    "logic.shop": (shop, lambda r: {"gold": r.randint(150, 240), "count": r.randint(2, 5), "potion": r.randint(11, 19), "sword": r.randint(35, 55),
                                    "percent": r.choice([12, 15, 18]), "shield": r.randint(7, 16)}),
    "logic.type_damage": (type_damage, lambda r: {"fire": 2 * r.randint(12, 48), "water": r.randint(13, 45)}),
}


def variant(task, n: int):
    """Variant n of a task, or the task itself where none exist."""
    if n <= 1 or task.id not in MAKERS:
        return task
    make, draw = MAKERS[task.id]
    made = make(**draw(random.Random(f"{task.id}:{n}")))
    return replace(task, prompt=made["prompt"], grader_args={**task.grader_args, "expected": made["expected"]})
