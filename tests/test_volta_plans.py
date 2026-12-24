"""Long orders: a plan first, then part by part with a fresh talk and a check."""

import json

import pytest

from atelier.client import Completion
from atelier.volta.agent import Agent
from atelier.volta.plans import Plan
from tests.test_volta import call, project, turn  # noqa: F401

PARTS = [{"title": "Fix cents", "todo": "Repair cents() in money.py", "check": "python3 app.py"}, {"title": "Write notes", "todo": "Create notes.txt", "check": ""}]


def start(project, tmp_path, stopped=lambda: False):  # noqa: F811
    events = []
    return Agent(project, tmp_path / "home", lambda event, **d: events.append({"event": event, **d}), lambda **q: "yes", stopped), events


def model(turns, seen):
    it = iter(turns)

    def chat(msgs, **k):
        seen.append((json.loads(json.dumps(msgs)), [t["function"]["name"] for t in k["tools"]]))
        t = next(it)
        if isinstance(t, Exception):
            raise t
        return t
    return chat


def planned(project, tmp_path, parts=PARTS):  # noqa: F811
    a, events = start(project, tmp_path)
    a.mode, seen = "plan", []
    a.work("make it right", model([turn(call("write_file", path="x.py", content="1")), turn(call("submit_plan", parts=parts))], seen), 8192)
    a.mode = "edit"
    a.free["change"] = True
    return a, events, seen


def test_planning_changes_nothing(project, tmp_path):  # noqa: F811
    a, events, seen = planned(project, tmp_path)
    assert not (project / "x.py").exists() and "does not work while planning" in seen[1][0][-1]["content"]
    assert "submit_plan" in seen[0][1] and "run" not in seen[0][1] and "edit_file" not in seen[0][1]
    p = [e for e in events if e["event"] == "proposal"][-1]
    assert p["state"] == "wait" and [x["title"] for x in p["parts"]] == ["Fix cents", "Write notes"] and events[-1]["event"] == "idle"


def test_every_part_starts_fresh_and_is_checked(project, tmp_path):  # noqa: F811
    a, events, _ = planned(project, tmp_path)
    seen, events[:] = [], []
    a.follow(model([turn(text="Done, cents works now."),  # a lie: the check fails
                    turn(call("read_file", path="money.py")), turn(call("edit_file", path="money.py", old="t[:1]", new="t")), turn(text="cents() reads the whole number."),
                    turn(call("write_file", path="notes.txt", content="ok")), turn(text="notes.txt is there.")], seen), 8192)
    assert "does not pass yet" in seen[1][0][-1]["content"] and (project / "notes.txt").exists()
    second = seen[4][0]
    assert len(second) == 2 and "Result: cents() reads the whole number." in second[1]["content"] and "Do part 2 now" in second[1]["content"]
    assert "Nothing comes after this part" in second[1]["content"] and "Nothing comes after" not in seen[0][0][1]["content"]
    assert [e["part"] for e in events if e["event"] == "task"] == [[1, 2], [2, 2]] and [e["event"] for e in events].count("idle") == 1
    assert [e for e in events if e["event"] == "proposal"][-1]["state"] == "done" and "notes.txt is there" in a.msgs[-1]["content"]


def test_stops_at_a_part_that_never_passes_then_skips_it(project, tmp_path):  # noqa: F811
    a, events, _ = planned(project, tmp_path)
    a.follow(model([turn(text="Done.")] * 4, seen := []), 8192)
    assert len(seen) == 4 and a.plan.data["state"] == "stopped" and [p["state"] for p in a.plan.parts] == ["open", "open"]
    b, _ = start(project, tmp_path)  # after a restart
    b.mode, b.free["change"] = "edit", True
    b.follow(model([turn(text="Nothing to note.")], []), 8192, skip=True)
    assert [p["state"] for p in b.plan.parts] == ["skipped", "done"] and b.plan.data["state"] == "done"


def test_a_crash_and_a_changed_plan(project, tmp_path):  # noqa: F811
    a, events, _ = planned(project, tmp_path)
    with pytest.raises(RuntimeError):
        a.follow(model([RuntimeError("gone")], []), 8192)
    assert events[-1]["event"] == "idle" and Plan(tmp_path / "home" / "plan.json").data["state"] == "stopped"
    a.plan.parts[0]["state"] = "done"
    a.plan.change([{"title": "Only this", "todo": "", "check": ""}])
    assert [p["title"] for p in a.plan.parts] == ["Fix cents", "Only this"]


def test_a_plan_only_in_words_is_asked_for_once(project, tmp_path):  # noqa: F811
    a, events = start(project, tmp_path)
    a.mode = "plan"
    a.work("x", model([Completion(content="First this. " * 30, tool_calls=[], finish_reason="stop", prompt_tokens=1, output_tokens=1), turn(call("submit_plan", parts=PARTS))], []), 8192)
    assert a.plan.data["state"] == "wait"


def test_a_message_reaches_the_later_parts(project, tmp_path):  # noqa: F811
    a, events, _ = planned(project, tmp_path, [{**p, "check": ""} for p in PARTS])
    seen, turns = [], iter([turn(call("list_files")), turn(text="One."), turn(text="Two.")])

    def chat(msgs, **k):
        seen.append(json.loads(json.dumps(msgs)))
        if len(seen) == 1:
            a.note("use tabs")
        return next(turns)
    a.follow(chat, 8192)
    assert "use tabs" in seen[-1][1]["content"]


def test_the_model_hears_before_it_forgets(project, tmp_path, monkeypatch):  # noqa: F811
    from atelier.volta import agent as A
    a = A.Agent(project, tmp_path / "x", lambda event, **d: None, lambda **q: "yes")
    a.msgs = [{"role": "system", "content": "s"}, *({"role": "tool", "content": "r" * 900} for _ in range(12))]
    a.shorten(3000, 8192)
    assert not a.warned
    a.shorten(4500, 8192)
    a.shorten(4600, 8192)
    assert a.msgs[-1]["content"].count("nearly used up") == 1 and A.GONE not in [m["content"] for m in a.msgs]
    a.shorten(6500, 8192)
    assert A.GONE in [m["content"] for m in a.msgs] and not a.warned
    monkeypatch.setattr(A, "STEPS", 20)
    b = A.Agent(project, tmp_path / "y", lambda event, **d: None, lambda **q: "yes")
    b.work("look", lambda msgs, **k: turn(call("list_files")), 80_000)
    late = [m["content"] for m in b.msgs if "steps are left" in str(m["content"])]
    assert ["Only 15" in late[0], "Only 5" in late[1], len(late)] == [True, True, 2]
