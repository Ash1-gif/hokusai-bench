import json
import time

from atelier import duel
from atelier.mcp_bridge import run_mcp_task
from atelier.tasks import load_tasks
from test_canvas_mcp import FakeClient
from test_pixel import GOOD


def test_mcp_run_records_timeline(tmp_path):
    task = next(t for t in load_tasks() if t.id == "canvas.water_sprite")
    wall0 = time.time()
    run_mcp_task(FakeClient(), [{"role": "user", "content": "x"}], task.tools, tmp_path, "test",
                 max_steps=6, max_tokens=100, temperature=0.6, seed=1, reasoning="off", deadline=1e18)
    tl = duel.collect_timeline(tmp_path, wall0)
    assert tl and tl["duration"] >= 0
    assert tl["events"][-1]["grid"] == GOOD
    assert all(e["t"] >= 0 for e in tl["events"])
    phases = [x["phase"] for x in tl["turns"]]
    assert phases[:2] == ["think", "act"]


def _run(tmp_path, rows):
    return {"dir": tmp_path, "rows": rows}


def _row(model, reasoning, attempt="1/1", timeline=None):
    return {"task_id": "canvas.water_sprite", "task_title": "Wasser", "model": model, "reasoning": reasoning,
            "attempt": attempt, "status": "ok", "score": 80.0, "passed": True, "timeline": timeline,
            "total_s": 12.0, "device_label": "PC · abc", "artifact": "works/x.png"}


def test_pick_and_page(tmp_path):
    (tmp_path / "works").mkdir()
    tl = {"events": [{"t": 1.0, "kind": "canvas", "w": 16, "h": 16, "grid": GOOD, "palette": {".": None, "K": "#000"},
                      "last": "rect", "frame": 0, "frames": 1}], "turns": [{"t": 0, "phase": "think", "turn": 1}]}
    (tmp_path / "works" / "a.timeline.json").write_text(json.dumps(tl), encoding="utf-8")
    rows = [_row("a", "on", timeline="works/a.timeline.json"), _row("a", "nicht abschaltbar"),
            _row("b", "off", "2/3"), _row("b", "off", "1/3")]
    cands = duel.candidates([_run(tmp_path, rows)])["canvas.water_sprite"]
    # one entry per model and mode; first attempt, never the best one
    assert {(c["model"], c["mode"]) for c in cands} == {("a", "on"), ("a", "off"), ("b", "off")}
    sides = duel.pick(cands, ["a", "b"])
    assert [(s["model"], s["mode"]) for s in sides] == [("a", "off"), ("b", "off")]
    sides = duel.pick(cands, ["a@on", "a@off"])
    page = duel.render_page({"id": "canvas.water_sprite", "title": "Wasser"}, sides)
    assert "Künstler A" in page and '"recorded": true' in page and "</script>" in page
    # blind: no model name in the visible markup, only in the data blob
    visible = page.split('<script type="application/json"')[0]
    assert ">a<" not in visible


def test_gallery_lists_runs(tmp_path):
    from atelier import gallery
    run = tmp_path / "2026-01-01_10-00-00"
    (run / "works").mkdir(parents=True)
    (run / "profile.json").write_text(json.dumps({"hardware": {"device_model": "PC"}, "device_profile_hash": "abc"}))
    (run / "plan.json").write_text(json.dumps({"suite": "standard", "mode": "standard", "finished": True}))
    (run / "runs.jsonl").write_text("\n".join(json.dumps({**_row(m, "off"), "task_version": 1, "suite": "D",
                                                          "attempt_key": m}) for m in ("a", "b")))
    runs = gallery.list_runs(tmp_path, {})
    assert runs[0]["mode"] == "standard" and runs[0]["finished"]
    assert {e["model"] for e in runs[0]["entries"]} == {"a", "b"}
    assert runs[0]["duels"][0]["artists"] == ["a@off", "b@off"]


def test_gallery_points_hold_only_comparable_tasks():
    from atelier import gallery
    base = {"model": "a", "reasoning": "off", "suite": "B", "status": "ok", "task_hash": "h1", "level": "medium"}
    rows = [{**base, "task_id": "x", "score": 50.0}, {**base, "task_id": "x", "score": 100.0},
            {**base, "task_id": "basic", "score": 100.0, "level": "easy"},
            {**base, "task_id": "skipped", "score": None, "status": "unsupported"},
            {**base, "task_id": "x", "score": 0.0, "reasoning": "on"}, {**base, "task_id": "x", "score": 0.0, "model": "b"}]
    assert gallery._points(rows, "a", "off") == {"x@h1": {"suite": "B", "points": 75.0}}
