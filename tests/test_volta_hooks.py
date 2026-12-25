"""Hooks: the file, and what they may do to an order. With real small programs."""

import json
import sys
from types import SimpleNamespace

import pytest

from atelier.volta import hooks as H
from atelier.volta.agent import Agent
from atelier.volta.studio import Volta
from atelier.volta.tools import ToolError
from tests.test_volta import call, project, turn  # noqa: F401


@pytest.fixture
def hooks(tmp_path):
    return H.Hooks(tmp_path / "hooks.json")


def program(tmp_path, name, code):
    (tmp_path / f"{name}.py").write_text("import json, sys\nd = json.load(open(0, encoding='utf-8'))\n" + code)
    return f'"{sys.executable}" "{tmp_path / (name + ".py")}"'


def work(project, tmp_path, hooks, turns, stopped=lambda: False):  # noqa: F811
    events, seen = [], []
    a = Agent(project, tmp_path / "home", lambda event, **d: events.append({"event": event, **d}), lambda **q: "yes", stopped)
    a.hooks, it = hooks, iter(turns)

    def chat(msgs, **k):
        seen.append(json.loads(json.dumps(msgs)))
        return next(it)
    a.work("repair it", chat, 8192)
    return a, events, seen


def test_file(hooks, tmp_path):
    hooks.add("after-edit", "cargo fmt", str(tmp_path / "app"))
    hooks.add("", json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "beep"}]}]}}))
    a, b = hooks.shown()
    assert (a["when"], a["command"], a["project"], a["on"]) == ("After a file changed", "cargo fmt", "app", True) and b["when"] == "When Volta is done"
    assert hooks.due("PostToolUse", tmp_path / "app", "edit_file") and not hooks.due("PostToolUse", tmp_path / "app", "run") and not hooks.due("PostToolUse", tmp_path, "edit_file")
    hooks.switch(a["id"], False)
    assert not hooks.due("PostToolUse", tmp_path / "app", "edit_file")
    hooks.remove(a["id"])
    assert [h["command"] for h in hooks.shown()] == ["beep"]
    for when, what in (("never", "x"), ("done", " "), ("", "{no"), ("", '{"SubagentStop": []}')):
        with pytest.raises(ToolError):
            hooks.add(when, what)
    assert len(hooks.shown()) == 1
    hooks.path.write_text('{"hooks": {"Stop": [{"matcher": "(", "hooks": []}]}}')
    with pytest.raises(ToolError):
        hooks.shown()


def test_a_guard_stops_the_call_and_the_model_reads_why(project, tmp_path, hooks):  # noqa: F811
    hooks.add("before-edit", program(tmp_path, "guard", "if d['tool_name'] == 'Edit' and d['tool_input']['file_path'].endswith('money.py'): print('money.py is locked', file=sys.stderr); sys.exit(2)"))
    before = (project / "money.py").read_text()
    a, events, seen = work(project, tmp_path, hooks, [turn(call("read_file", path="money.py")), turn(call("edit_file", path="money.py", old="t[:1]", new="t")), turn(text="It is locked.")])
    assert (project / "money.py").read_text() == before and "money.py is locked" in seen[-1][-1]["content"]
    used = [(e["name"], e["result"]) for e in events if e["event"] == "used"]
    assert used == [("read_file", "ok"), ("hook", "bad"), ("edit_file", "bad")]


def test_a_formatter_keeps_undo_working(project, tmp_path, hooks):  # noqa: F811
    hooks.add("after-edit", program(tmp_path, "form", "p = d['tool_input']['file_path']; t = open(p).read(); open(p, 'w').write(t + '# formatted\\n')"))
    before = (project / "money.py").read_text()
    a, events, seen = work(project, tmp_path, hooks, [turn(call("read_file", path="money.py")), turn(call("edit_file", path="money.py", old="t[:1]", new="t")), turn(call("run", command="echo ok")), turn(text="Done.")])
    assert (project / "money.py").read_text().endswith("# formatted\n")
    step = next(s for s in a.steps.values() if s["kind"] == "change")
    assert "+# formatted" in step["diff"] and any("Read it again" in str(m["content"]) for m in seen[-1])
    assert a.undo(step["id"]) == "" and (project / "money.py").read_text() == before


def test_not_done_before_the_hook_agrees(project, tmp_path, hooks):  # noqa: F811
    hooks.add("done", program(tmp_path, "stop", "print('run the tests first', file=sys.stderr); sys.exit(2)"))
    a, events, seen = work(project, tmp_path, hooks, [turn(text="Done.")] * 9)
    assert len(seen) == 4 and "run the tests first" in seen[-1][-1]["content"]  # three times at most


def test_order(project, tmp_path, hooks):  # noqa: F811
    hooks.add("order", program(tmp_path, "more", "print('branch: main')"))
    a, events, seen = work(project, tmp_path, hooks, [turn(text="Done.")])
    assert "branch: main" in seen[0][-1]["content"]
    hooks.add("order", program(tmp_path, "no", "print(json.dumps({'decision': 'block', 'reason': 'not today'}))"))
    a, events, seen = work(project, tmp_path, hooks, [])
    assert not seen and "not today" in [e for e in events if e["event"] == "say"][-1]["text"] and events[-1]["event"] == "idle"


def test_a_broken_hook_stops_nothing(project, tmp_path, hooks):  # noqa: F811
    hooks.add("order", "this-program-does-not-exist-anywhere")
    hooks.add("order", program(tmp_path, "slow", "import time; time.sleep(30)"))
    file = json.loads(hooks.path.read_text())
    file["hooks"]["UserPromptSubmit"][1]["hooks"][0]["timeout"] = 1
    hooks.path.write_text(json.dumps(file))
    a, events, seen = work(project, tmp_path, hooks, [turn(text="Done.")])
    say = [e["say"] for e in events if e["event"] == "used"]
    assert len(seen) == 1 and len(say) == 2 and all(s.startswith("Did not work") for s in say) and "not finished after 1 s" in say[1]


def test_commands_of_the_app(tmp_path, hooks):
    v, said = Volta.__new__(Volta), []
    v.hooks, v.agent, v.say = hooks, SimpleNamespace(root=tmp_path / "app"), lambda e, **d: said.append((e, d))
    v.hook({"do": "add", "when": "done", "command": "beep", "here": True})
    v.hook({"do": "remove", "id": "Stop:7:7"})
    assert said[0][1]["hooks"][0]["project"] == "app" and said[0][1]["moments"] and "not there" in said[1][1]["problem"]
