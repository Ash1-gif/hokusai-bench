"""Overview of all sessions for the app: gallery cards and the local leaderboard.

One entry per results folder: when, which depth, which artists with their scores, the best works as
small pictures, and which duels are possible. No paths except the report files the app opens itself.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from atelier import duel, summary
from atelier.report import _work, load_run

AREAS = ["A", "B", "C", "D", "E", "F"]


def _entry(m: dict[str, Any]) -> dict[str, Any]:
    at = m.get("atelier") or {}
    return {"model": m["model"], "mode": duel._mode(m.get("reasoning")), "reasoning": m.get("reasoning"),
            "quant": m.get("quant"), "score": at.get("score"), "tier": at.get("tier"),
            "areas": {a: (at.get("areas") or {}).get(a) for a in AREAS},
            "tested": at.get("tested") or [], "decode_tps": m.get("decode_tps"),
            "prefill_tps": m.get("prefill_tps"), "tasks_total": m.get("tasks_total"),
            "basics": m.get("basics"), "skipped": sum(len(v) for v in (m.get("unsupported") or {}).values()),
            "tasks_passed": m.get("tasks_passed"), "timeouts": m.get("timeouts"), "errors": m.get("errors"),
            "not_comparable": bool(m.get("not_comparable"))}


def _points(rows: list[dict[str, Any]], model: str, reasoning: str | None) -> dict[str, dict[str, Any]]:
    """Mean points per task beyond the basics. The key holds the task's hash, so only identical tasks are ever compared."""
    points: dict[str, list[float]] = {}
    suites: dict[str, str] = {}
    for r in rows:
        if (r["model"] == model and (r.get("reasoning") or "-") == (reasoning or "-") and r["suite"] != "A"
                and r["status"] in summary.GRADED and r.get("score") is not None and summary.level(r) != "easy"):
            key = f"{r['task_id']}@{r.get('task_hash')}"
            points.setdefault(key, []).append(r["score"])
            suites[key] = r["suite"]
    return {k: {"suite": suites[k], "points": round(sum(v) / len(v), 1)} for k, v in points.items()}


def _title(task_id: str, german: str | None) -> str:
    """English title for the app where one exists, else the German short title."""
    from atelier.report.i18n import TASK_TITLES_EN
    return TASK_TITLES_EN.get(task_id) or (german or task_id).split(":")[-1].strip()


def _works(run: dict[str, Any], n: int) -> list[dict[str, Any]]:
    rows = [r for r in run["rows"] if r.get("artifact") and r.get("status") == "ok"]
    rows.sort(key=lambda r: (-((r.get("jury") or {}).get("punkte") or -1), -(r.get("score") or 0)))
    out, seen = [], set()
    for r in rows:
        if r["task_id"] in seen:  # one picture per task, so the cards show variety
            continue
        img = _work(run["dir"], r)
        if not img:
            continue
        seen.add(r["task_id"])
        out.append({"task": r["task_id"], "title": _title(r["task_id"], r.get("task_title")), "model": r["model"],
                    "score": r.get("score"), "img": img})
        if len(out) >= n:
            break
    return out


def run_info(run_dir: Path, cfg: dict[str, Any], thumbs: int = 4) -> dict[str, Any] | None:
    try:
        run = load_run(run_dir)
    except (OSError, ValueError, KeyError):
        return None
    plan = run["plan"]
    is_score = (run_dir / "score.json").exists()
    models = [] if is_score else summary.model_summary(run["rows"], cfg.get("weights") or {},
                                                        (cfg.get("score") or {}).get("weights"))
    report = run_dir / "report.html"
    cands = duel.candidates([run]) if not is_score else {}
    return {
        "name": run_dir.name, "kind": "score" if is_score else "run",
        "started": plan.get("started"), "finished": bool(plan.get("finished")),
        "suite": plan.get("suite"), "mode": plan.get("mode"), "repetitions": plan.get("repetitions"),
        "reasoning": plan.get("reasoning"), "planned_models": plan.get("models") or [],
        "attempts": len(run["rows"]), "device": run["label"],
        "report": str(report.resolve()) if report.exists() else None,
        "entries": [{**_entry(m), "points": _points(run["rows"], m["model"], m.get("reasoning"))} for m in models],
        "works": [] if is_score else _works(run, thumbs),
        "dir": str(run_dir.resolve()),
        "duels": [{"task": t, "title": _title(t, cs[0]["row"].get("task_title")),
                   "artists": sorted({f"{c['model']}@{c['mode']}" for c in cs})} for t, cs in sorted(cands.items())],
        "duel_pages": [{"task": p.stem[len("duel-"):], "path": str(p.resolve())}
                       for p in sorted(run_dir.glob("duel-*.html"))],
    }


def list_runs(rdir: Path, cfg: dict[str, Any], thumbs: int = 4) -> list[dict[str, Any]]:
    if not rdir.is_dir():
        return []
    dirs = sorted((p for p in rdir.iterdir() if (p / "runs.jsonl").exists()), reverse=True)
    return [info for d in dirs if (info := run_info(d, cfg, thumbs))]
