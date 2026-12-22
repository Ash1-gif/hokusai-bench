"""Graders for Suite C (tool use) based on the mock shop's call log."""

from __future__ import annotations

from atelier.graders import Grade, Outcome, grader, mentions, strip_thinking
from atelier.mocktools import canonical_item


def _metrics(outcome: Outcome) -> dict:
    calls = outcome.tool_trace
    total = len(calls)
    valid = sum(1 for c in calls if c["valid"])
    args_ok = sum(1 for c in calls if c["args_ok"])
    return {"total": total, "valid": valid, "args_ok": args_ok}


@grader("tools.scenario")
def scenario(task, outcome: Outcome) -> Grade:
    """Score: solved 60, valid calls 20, efficiency 20. Restraint tasks: any call fails the task."""
    a = task.grader_args
    m = _metrics(outcome)
    answer = strip_thinking(outcome.content).lower()
    checks: dict[str, bool] = {}

    for word in a.get("answer_contains", []):
        checks[f"Antwort nennt '{word}'"] = mentions(answer, word)
    for word in a.get("answer_excludes", []):
        checks[f"Antwort ohne '{word}'"] = word.lower() not in answer
    if a.get("forbid_orders"):
        checks["nichts bestellt"] = not outcome.mock_state.get("orders")
    for want in a.get("expect_calls", []):
        checks[f"Aufruf {want['name']}"] = any(
            c["name"] == want["name"] and c["args_ok"] and all(
                canonical_item(c["args"].get(k)) == v if k == "item" else c["args"].get(k) == v
                for k, v in want.get("args", {}).items())
            for c in outcome.tool_trace)
    orders = outcome.mock_state.get("orders", [])
    for want in a.get("expect_orders", []):
        got = sum(o["quantity"] for o in orders if o["item"] == want["item"])
        checks[f"{want['quantity']}× {want['item']} bestellt"] = got == want["quantity"]
    if a.get("no_other_orders"):
        wanted = {w["item"] for w in a.get("expect_orders", [])}
        checks["keine falschen Bestellungen"] = all(o["item"] in wanted for o in orders)
    if a.get("parallel"):
        names = a["parallel"]
        checks["parallel in einer Antwort"] = any(
            sorted(c["function"]["name"] for c in turn if c["function"]["name"] in names) == sorted(names)
            or len([c for c in turn if c["function"]["name"] in names]) >= len(names)
            for turn in outcome.final_turn_calls)
    if a.get("forbid_calls"):
        checks["kein Werkzeug benutzt"] = m["total"] == 0
    if outcome.mock_state.get("stopped"):
        checks["innerhalb der Schrittgrenze fertig"] = False

    solved = all(checks.values()) if checks else False
    optimal = int(a.get("optimal_calls", 0))
    if a.get("forbid_calls"):
        score = 100.0 if solved else 0.0
    else:
        valid_ratio = m["valid"] / m["total"] if m["total"] else 0.0
        efficiency = min(1.0, optimal / m["total"]) if m["total"] else 0.0
        score = 60.0 * solved + 20.0 * valid_ratio + 20.0 * efficiency
    failed = [k for k, ok in checks.items() if not ok]
    details = (f"{m['valid']}/{m['total']} gültige Aufrufe, {m['args_ok']} mit richtigen Argumenten, "
               f"Optimum {optimal}")
    details += " · gelöst" if solved else " · nicht gelöst: " + "; ".join(failed)
    extra = {"tool_calls_valid": m["valid"], "tool_calls_total": m["total"],
             "tool_calls_args_ok": m["args_ok"], "solved": solved,
             "calls_over_optimum": max(0, m["total"] - optimal)}
    return Grade(round(score, 1), solved, details, extra=extra)
