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


def test_notes_stay_and_nothing_is_read_twice(project, tmp_path):  # noqa: F811
    from atelier.volta import agent as A
    a = A.Agent(project, tmp_path / "x", lambda event, **d: None, lambda **q: "yes")
    (project / "long.py").write_text("\n".join(f"value_{i} = {i}" for i in range(100)))
    look = call("read_file", path="long.py")
    turns = iter([turn(look), turn(look), turn(look), turn(call("write_file", path="new.txt", content="x")), turn(text="Done.")])
    a.work("look", lambda msgs, **k: next(turns), 80_000)
    out = [m["content"] for m in a.msgs if m["role"] == "tool"]
    assert "value_7 = 7" in out[0] and "read this already" in out[1] and "value_7" not in out[1] and "value_7 = 7" in out[2]
    a.msgs = [m for m in a.msgs if m["role"] != "tool"]
    a.read = {"long.pyAll 100 lines": out[0]}
    assert "with the tool note" in a.use("read_file", {"path": "long.py"})

    said = iter([turn(call("note", text="long.py:7 holds the seven")), turn(call("submit_plan", parts=[{"title": "One", "todo": "do it"}, {"title": "Two", "todo": "do more"}]))])
    a.mode = "plan"
    a.work("plan it", lambda msgs, **k: next(said), 80_000)
    assert a.plan.data["found"] == ["long.py:7 holds the seven"]
    a.mode, briefs, work = "edit", [], iter([turn(call("note", text="part one is odd")), turn(text="ok"), turn(text="ok")])

    def chat(msgs, **k):
        briefs.append(msgs[1]["content"])
        return next(work)
    a.follow(chat, 80_000)
    assert "- long.py:7 holds the seven" in briefs[0] and "part one is odd" not in briefs[0] and "- part one is odd" in briefs[-1]


def test_a_missing_package_is_named_once_and_downloads_asked_once(project, tmp_path, monkeypatch):  # noqa: F811
    from atelier.volta import agent as A
    asked = []
    a = A.Agent(project, tmp_path / "x", lambda event, **d: None, lambda **q: asked.append(q["text"]) or ("no" if "internet" in q["text"] else "yes"))
    monkeypatch.setattr(A.T, "boxed", lambda: True)
    monkeypatch.setattr(A.T, "run", lambda *x, **k: (1, "ModuleNotFoundError: No module named 'PIL'"))
    a.begin("test it")
    first, again = a.check("python3 x.py"), a.check("python3 y.py")
    assert "PIL is not installed for this project" in first and "not installed" not in again
    (project / "helper.py").write_text("")
    monkeypatch.setattr(A.T, "run", lambda *x, **k: (1, "ModuleNotFoundError: No module named 'helper'"))
    assert "not installed" not in a.check("python3 z.py")
    assert "did not allow this download" in a.check("pip install pillow", net=True)
    with pytest.raises(A.T.ToolError, match="already said no"):
        a.check("uv pip install pillow", net=True)
    assert sum("internet" in t for t in asked) == 1
    a.begin("next order")
    a.check("pip install pillow", net=True)
    assert sum("internet" in t for t in asked) == 2


def test_few_hits_come_with_the_lines_around_them(project):  # noqa: F811
    from atelier.volta import tools as T
    (project / "big.py").write_text("\n".join(f"line_{i}" for i in range(1, 60)))
    out = T.around(project, T.search(project, "line_(20|40)$", "big.py"))
    assert out.startswith("big.py:20: line_20\nbig.py:40: line_40\n") and "\n16: line_16\n" in out and "\n28: line_28\n…\n36: line_36" in out and "line_30" not in out
    many = T.search(project, "line_", "big.py")
    assert T.around(project, many) == many and T.around(project, "nothing found") == "nothing found"
