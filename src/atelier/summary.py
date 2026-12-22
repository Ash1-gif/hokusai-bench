"""Aggregate runs.jsonl into per-model, per-task and per-suite numbers (summary.csv and the report)."""

from __future__ import annotations

import csv
import json
import math
import statistics
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

GRADED = ("ok", "timeout")


@lru_cache(maxsize=1)
def _levels() -> dict[str, str]:
    from atelier.tasks import load_tasks
    return {t.id: t.level for t in load_tasks()}


def level(row: dict[str, Any]) -> str:
    """Level of the task; sessions from before the levels take it from today's task files."""
    return row.get("level") or _levels().get(row.get("task_id"), "medium")


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def latest_versions(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Keep only rows of the newest version of each task (a resumed run can hold older ones).
    Results of different task versions are never mixed; the hidden rows stay in runs.jsonl."""
    newest: dict[str, int] = {}
    for r in rows:
        tid, v = r.get("task_id"), r.get("task_version")
        if isinstance(v, int) and v > newest.get(tid, -1):
            newest[tid] = v
    kept = [r for r in rows if r.get("task_version") == newest.get(r.get("task_id"), r.get("task_version"))]
    return kept, len(rows) - len(kept)


def _stats(values: list[float]) -> tuple[float | None, float | None]:
    vals = [v for v in values if v is not None]
    if not vals:
        return None, None
    mean = statistics.fmean(vals)
    sd = statistics.stdev(vals) if len(vals) > 1 else None
    return mean, sd


def device_label(row: dict[str, Any]) -> str:
    return row.get("device_label") or row.get("device_profile_hash", "?")


def task_table(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One line per device × model × task version × reasoning × case."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        key = (device_label(r), r["model"], r["suite"], r["task_id"], r["task_version"],
               r.get("reasoning") or "-", r.get("case") or "")
        groups[key].append(r)
    out = []
    for (device, model, suite, task, version, reasoning, case), grp in sorted(groups.items()):
        graded = [g for g in grp if g["status"] in GRADED]
        score, score_sd = _stats([g.get("score") for g in graded])
        pp, pp_sd = _stats([g.get("prefill_tps") for g in grp if g["status"] == "ok"])
        tg, tg_sd = _stats([g.get("decode_tps") for g in grp if g["status"] == "ok"])
        bench_sd = grp[0].get("tps_stddev")  # llama-bench reports the spread of its own repetitions
        if len(grp) == 1 and bench_sd is not None:
            if grp[0].get("prefill_tps"):
                pp_sd = bench_sd
            if grp[0].get("decode_tps"):
                tg_sd = bench_sd
        secs, _ = _stats([g.get("total_s") for g in graded])
        ttft, _ = _stats([g.get("ttft_s") for g in grp if g["status"] == "ok"])
        statuses = sorted({g["status"] for g in grp})
        out.append({
            "device": device, "model": model, "suite": suite, "task_id": task, "task_version": version,
            "reasoning": reasoning, "case": case, "n": len(grp),
            "status": "/".join(statuses),
            "score_mean": _r(score), "score_sd": _r(score_sd),
            "passed": sum(1 for g in graded if g.get("passed")),
            "prefill_tps": _r(pp), "prefill_sd": _r(pp_sd),
            "decode_tps": _r(tg), "decode_sd": _r(tg_sd),
            "ttft_s": _r(ttft, 3), "total_s": _r(secs),
            "details": next((g.get("grader_details") for g in reversed(grp) if g.get("grader_details")), ""),
        })
    return out


def _r(v: float | None, nd: int = 1) -> float | None:
    return None if v is None else round(v, nd)


def headline_speed(rows: list[dict[str, Any]], device: str, model: str) -> dict[str, Any]:
    """Prompt and answer speed: llama-bench at depth 0 if present, else the streamed requests."""
    all_a = [r for r in rows if device_label(r) == device and r["model"] == model and r["suite"] == "A"]
    mine = [r for r in all_a if r["status"] == "ok" and r.get("task_id") != "speed.offload"]
    lb_pp = [r["prefill_tps"] for r in mine if r.get("measured_by") == "llama-bench"
             and r.get("prefill_tps") and str(r.get("case", "")).endswith("@d0")]
    lb_tg = [r["decode_tps"] for r in mine if r.get("measured_by") == "llama-bench"
             and r.get("decode_tps") and str(r.get("case", "")).endswith("@d0")]
    lb_pp_deep = [r["prefill_tps"] for r in mine if r.get("measured_by") == "llama-bench"
                  and r.get("prefill_tps") and not str(r.get("case", "")).endswith("@d0")]
    lb_tg_deep = [r["decode_tps"] for r in mine if r.get("measured_by") == "llama-bench"
                  and r.get("decode_tps") and not str(r.get("case", "")).endswith("@d0")]
    st_pp = [r["prefill_tps"] for r in mine if r.get("case") == "prompt4k" and r.get("prefill_tps")]
    st_tg = [r["decode_tps"] for r in mine if r.get("case") == "antwort600" and r.get("decode_tps")]
    ttft = [r["ttft_s"] for r in mine if r.get("case") == "kurz" and r.get("ttft_s")]
    sustained = next((r.get("sustained") for r in mine if r.get("case") == "sustained"), None)
    # Offload curve: answer speed per GPU layer count; levels that did not run are kept as None (not 0).
    offload: dict[str, Any] = {}
    for r in all_a:
        if r.get("task_id") == "speed.offload" and str(r.get("case", "")).startswith(("tg@", "pp@")):
            lvl = str(r["case"]).split("@ngl", 1)[1]
            entry = offload.setdefault(lvl, {"ngl": r.get("ngl"), "tg": None, "pp": None})
            if r["status"] == "ok":
                entry[r["case"][:2]] = _r(r.get("decode_tps") or r.get("prefill_tps"))
    context: dict[str, Any] = {}
    for case in ("ctx1k", "ctx4k", "ctx16k"):
        grp = [r for r in mine if r.get("case") == case]
        if grp:
            context[case] = {"ttft_s": _r(_stats([r["ttft_s"] for r in grp if r.get("ttft_s")])[0], 2),
                             "prefill_tps": _r(_stats([r["prefill_tps"] for r in grp if r.get("prefill_tps")])[0])}
    return {
        "prefill_tps": _r(_stats(lb_pp or st_pp)[0]),
        "decode_tps": _r(_stats(lb_tg or st_tg)[0]),
        "prefill_tps_8k": _r(_stats(lb_pp_deep)[0]),
        "decode_tps_8k": _r(_stats(lb_tg_deep)[0]),
        "stream_prefill_tps": _r(_stats(st_pp)[0]),
        "stream_decode_tps": _r(_stats(st_tg)[0]),
        "ttft_s": _r(_stats(ttft)[0], 2),
        "source": "llama-bench" if lb_tg else ("Stream" if st_tg else None),
        "sustained": sustained,
        "offload": offload or None,
        "context_curve": context or None,
    }


def model_summary(rows: list[dict[str, Any]], weights: dict[str, float] | None = None,
                  area_weights: dict[str, float] | None = None) -> list[dict[str, Any]]:
    """Per device × model × reasoning: suite scores (0-100), speed, quality per minute."""
    by_model: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by_model[(device_label(r), r["model"])].append(r)
    speeds = {k: headline_speed(rows, *k) for k in by_model}
    best_tg = max((s["decode_tps"] or 0) for s in speeds.values()) if speeds else 0
    out = []
    for (device, model), grp in sorted(by_model.items()):
        modes = sorted({r.get("reasoning") for r in grp if r["suite"] in "BCDEF" and r.get("reasoning")}) or ["-"]
        for mode in modes:
            entry: dict[str, Any] = {"device": device, "model": model, "reasoning": mode,
                                     "provider": grp[0].get("provider"), "quant": grp[0].get("quant"),
                                     **speeds[(device, model)]}
            suite_scores: dict[str, Any] = {}
            unsupported: dict[str, list[str]] = {}
            graded_rows = []
            basics: dict[str, bool] = {}
            for suite in "BCDEF":
                rs = [r for r in grp if r["suite"] == suite and (r.get("reasoning") or "-") == mode]
                per_task: dict[str, list[float]] = defaultdict(list)
                easy: set[str] = set()
                for r in rs:
                    if r["status"] in GRADED and r.get("score") is not None:
                        per_task[r["task_id"]].append(r["score"])
                        graded_rows.append(r)
                        if level(r) == "easy":
                            easy.add(r["task_id"])
                            basics[r["task_id"]] = basics.get(r["task_id"], False) or bool(r.get("passed"))
                    elif r["status"] == "unsupported":
                        unsupported.setdefault(suite, []).append(r["task_id"])
                # Easy tasks do not tell models apart: they count as passed or not. Alone in a suite they are all there is.
                if set(per_task) - easy:
                    per_task = {k: v for k, v in per_task.items() if k not in easy}
                if per_task:
                    suite_scores[suite] = round(statistics.fmean(statistics.fmean(v) for v in per_task.values()), 1)
                elif rs:
                    suite_scores[suite] = None
            entry["suite_scores"] = suite_scores
            entry["basics"] = {"passed": sum(basics.values()), "total": len(basics)}
            entry["unsupported"] = {k: sorted(set(v)) for k, v in unsupported.items()}
            entry["speed_index"] = round(100 * entry["decode_tps"] / best_tg, 1) if entry["decode_tps"] and best_tg else None
            minutes = sum(r.get("total_s") or 0 for r in graded_rows) / 60
            points = sum(r.get("score") or 0 for r in graded_rows)
            entry["points_per_minute"] = round(points / minutes, 1) if minutes > 0 else None
            entry["graded_minutes"] = round(minutes, 1)
            entry["errors"] = sum(1 for r in grp if r["status"] == "error")
            entry["timeouts"] = sum(1 for r in grp if r["status"] == "timeout")
            entry["not_comparable"] = any(r.get("comparable") is False for r in grp)
            entry["project_score"] = project_score(grp, mode, entry, weights or {})
            entry["atelier"] = atelier_score(entry, area_weights)
            done = [r for r in grp if r["suite"] in "BCDEF" and (r.get("reasoning") or "-") == mode]
            entry["tasks_total"] = len({r["task_id"] for r in done})
            entry["tasks_passed"] = len({r["task_id"] for r in done if r.get("passed")})
            out.append(entry)
    return out


AREAS = [("A", "Tempo"), ("B", "Qualität"), ("C", "Werkzeuge"), ("D", "Pixel-Art"), ("E", "3D-Szenen"),
         ("F", "Vektor-Design")]
DEFAULT_AREA_WEIGHTS = {"A": 20, "B": 25, "C": 20, "D": 15, "E": 10, "F": 10}
TIERS = [(85, "Meisterwerk"), (70, "Galerie-reif"), (50, "Skizze"), (0, "Entwurf")]


def _log_scale(value: float | None, lo: float, hi: float) -> float | None:
    """0 at lo, 100 at hi, logarithmic in between (doubling the speed always adds the same points)."""
    if not value or value <= 0:
        return None
    return round(max(0.0, min(100.0, 100 * math.log(value / lo) / math.log(hi / lo))), 1)


def tempo_score(entry: dict[str, Any]) -> float | None:
    """Fixed scale, so runs on different laptops stay comparable:
    answer speed 2→64 t/s and prompt reading 50→3200 t/s, both logarithmic, weighted 70/30."""
    tg = _log_scale(entry.get("decode_tps"), 2, 64)
    pp = _log_scale(entry.get("prefill_tps"), 50, 3200)
    if tg is None and pp is None:
        return None
    if pp is None:
        return tg
    if tg is None:
        return pp
    return round(0.7 * tg + 0.3 * pp, 1)


def tier(score: float | None) -> str:
    if score is None:
        return "–"
    return next(name for limit, name in TIERS if score >= limit)


def atelier_score(entry: dict[str, Any], weights: dict[str, float] | None = None) -> dict[str, Any]:
    """Overall score 0-100: weighted mean of the areas that were tested. Areas not run are left out
    (not counted as 0) and listed, so a reader sees what the number is based on."""
    w = {**DEFAULT_AREA_WEIGHTS, **(weights or {})}
    areas: dict[str, float | None] = {"A": tempo_score(entry)}
    for key in "BCDEF":
        areas[key] = entry["suite_scores"].get(key)
    have = {k: v for k, v in areas.items() if v is not None and w.get(k)}
    total = sum(w[k] for k in have)
    score = round(sum(w[k] * v for k, v in have.items()) / total, 1) if total else None
    return {"score": score, "tier": tier(score), "areas": areas, "weights": w,
            "tested": sorted(have), "missing": [k for k, _ in AREAS if k not in have]}


def project_score(grp: list[dict], mode: str, entry: dict, weights: dict[str, float]) -> dict[str, Any] | None:
    """Weighted mean of components. Keys: suite letters (B, C), task-id prefixes (tools, pixel, code), or 'speed'."""
    if not weights:
        return None
    parts = {}
    for key, w in weights.items():
        if key == "speed":
            value = entry.get("speed_index")
        elif key in ("A", "B", "C", "D", "E", "F"):
            value = entry["suite_scores"].get(key) if key != "A" else entry.get("speed_index")
        else:
            vals = [r["score"] for r in grp if r["task_id"].startswith(key) and r["status"] in GRADED
                    and r.get("score") is not None and (r.get("reasoning") or "-") == mode]
            value = statistics.fmean(vals) if vals else None
        parts[key] = value
    have = {k: v for k, v in parts.items() if v is not None}
    total_w = sum(weights[k] for k in have)
    if not total_w:
        return {"score": None, "parts": parts, "missing": sorted(set(parts) - set(have))}
    return {"score": round(sum(weights[k] * v for k, v in have.items()) / total_w, 1), "parts": parts,
            "missing": sorted(set(parts) - set(have))}


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    table = task_table(rows)
    if not table:
        path.write_text("", encoding="utf-8")
        return
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
