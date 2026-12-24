"""What the reader has to know to read the numbers right. One rule per function.

A rule gets one run and the settings, and returns sentences (German source text through t(), English in
i18n.py). A new note is a new function with @rule and a test in tests/test_report_notes.py; the report
itself needs no change. A rule says only what the data of the run show: older runs lack fields, then it
stays silent.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from typing import Any

from atelier.report.i18n import t

SAME = re.compile(r"(?<!nicht )(?<!not )\b(?:identisch|identical|keine (?:sichtbare )?bewegung|no (?:visible )?(?:motion|movement))", re.I)

Rule = Callable[[dict[str, Any], dict[str, Any]], list[str]]
RULES: list[Rule] = []


def rule(fn: Rule) -> Rule:
    RULES.append(fn)
    return fn


def known(value: Any) -> str:
    """A value for the reader: a missing one is called unknown, never None and never left empty."""
    return t("unbekannt") if value is None or value == "" else str(value)


def collect(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    return [text for r in RULES for text in r(run, cfg)]


@rule
def one_pass(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    """Every task ran once: small gaps between artists mean nothing (issue 8)."""
    from atelier.report import TIE_POINTS

    tries = Counter((r["model"], r.get("reasoning"), r["task_id"], r.get("case")) for r in run["rows"]
                    if r.get("suite") != "A" and r.get("score") is not None)
    if not tries or max(tries.values()) > 1:
        return []
    return [t("Nur ein Durchgang pro Auftrag. Abstände unter {n} Punkten sind nicht belastbar.", n=TIE_POINTS)]


@rule
def own_time_limits_are_named(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    """The protocol timeout is not the limit for every task: single tasks may have their own (issue 4)."""
    default = (run.get("plan") or {}).get("protocol", {}).get("task_timeout_s")
    if default is None:
        return []
    own: dict[str, float] = {}
    for r in run["rows"]:
        limit = r.get("timeout_s")
        if limit and limit != default:
            own.setdefault(r["task_id"], float(limit))
    if not own:
        return []
    parts = [f"{task_id} {limit:g} s" for task_id, limit in sorted(own.items())]
    return [t("Eigenes Zeitlimit: {p}. Sonst gelten {d} s.", p=", ".join(parts), d=f"{default:g}")]


@rule
def other_jury_is_named(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    """The fixed jury is missing and another model judged: the reader must know (issue 9)."""
    from atelier.jury import JURY_MODEL
    seen: set[str] = set()
    out: list[str] = []
    for r in run["rows"]:
        v = r.get("jury") or {}
        jm = v.get("jury_model")
        if jm and jm != JURY_MODEL and not v.get("cloud") and jm not in seen:
            seen.add(jm)
            out.append(t("Statt der festen Jury {j} hat {m} bewertet. Feste Jury laden: "
                         "bench models pull {j}", j=JURY_MODEL, m=jm))
    return out


@rule
def missing_image_part_is_named(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    """Image tasks could not run because the artist has no image file (issue 9)."""
    blind = {r["model"] for r in run["rows"] if r["task_id"].startswith("vision.") and r.get("status") == "unsupported"}
    return [t("Zu {m} fehlt die Bilddatei (mmproj). Bild-Aufträge konnten nicht laufen.", m=name)
            for name, meta in run["artists"].items() if name in blind and meta.get("image_part") is False]


@rule
def jury_against_measurement(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    """The jury calls the frames identical although pixels change (issue 14)."""
    return [t("{m}, {task}: Die Jury widerspricht der Messung. Sie nennt die Bilder gleich, gemessen ist Bewegung.",
              m=r["model"], task=r["task_id"]) for r in run["rows"] if jury_contradicts(r)]


def jury_contradicts(row: dict[str, Any]) -> bool:
    v = row.get("jury") or {}
    said = f"{v.get('begruendung', '')} {v.get('beschreibung', '')}"
    return any(d["change"] or any(d["move"]) for d in row.get("frame_diffs") or []) and bool(SAME.search(said))


def motion(row: dict[str, Any]) -> str:
    """Measured change from frame to frame, for the place next to the jury."""
    steps = [f"{100 * d['change']:.0f} %" + (f" + {max(map(abs, d['move']))} px" if any(d["move"]) else "") for d in row.get("frame_diffs") or []]
    return t("gemessene Änderung pro Bild: {d}", d=" / ".join(steps)) if steps else ""
