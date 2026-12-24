"""What the reader has to know to read the numbers right. One rule per function.

A rule gets one run and the settings, and returns sentences (German source text through t(), English in
i18n.py). A new note is a new function with @rule and a test in tests/test_report_notes.py; the report
itself needs no change. A rule says only what the data of the run show: older runs lack fields, then it
stays silent.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from atelier.report.i18n import t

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
def power_profile_is_known(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    """The power profile decides how fast the device works; a missing one is called unknown (issue 3)."""
    profile = (run.get("profile") or {}).get("power", {}).get("power_profile")
    if profile is None or profile == "":
        return [t("Energieprofil {p}", p=known(None))]
    return []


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
            out.append(t("Statt der festen Jury {j} hat {m} bewertet. Referenz-Jury fehlt: "
                         "bench models pull {j}.", j=JURY_MODEL, m=jm))
    return out


@rule
def missing_image_part_is_named(run: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    """An artist that could see images but has no image file (mmproj): image tasks could not run (issue 9)."""
    for name, meta in (run.get("artists") or {}).items():
        if meta.get("image_part") is False:
            return [t("Zu {m} fehlt die Bilddatei (mmproj). Bild-Aufträge konnten nicht laufen.", m=name)]
    return []
