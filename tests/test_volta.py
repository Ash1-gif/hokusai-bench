"""Volta without a model: tools, links of the map, permissions, undo, calls without marker."""

import json

import pytest

from atelier.client import Completion
from atelier.volta import tools as T
from atelier.volta.agent import Agent, loose_calls


def call(name, **a):
    return {"id": f"c{id(a)}", "type": "function", "function": {"name": name, "arguments": json.dumps(a)}}


def turn(*calls, text=""):
    return Completion(content=text, tool_calls=list(calls), finish_reason="stop", prompt_tokens=100, output_tokens=10)


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "project"
    p.mkdir()
    (p / "money.py").write_text("def cents(t):\n    return int(t[:1])\n")
    (p / "app.py").write_text("from money import cents\nassert cents('50') == 50, 'money.py is wrong'\nprint('ok')\n")
    return p


def agent(project, tmp_path, turns, answer="yes"):
    events, asked = [], []
    a = Agent(project, tmp_path / "home", lambda event, **d: events.append({"event": event, **d}), lambda **q: asked.append(q) or answer)
    it = iter(turns)
    a.work("repair it", lambda msgs, **k: next(it), 8192)
    return a, events, asked


def test_repair_links_and_undo(project, tmp_path):
    before = (project / "money.py").read_text()
    a, events, asked = agent(project, tmp_path, [
        turn(call("run", command="python3 app.py")), turn(call("read_file", path="money.py")),
        turn(call("edit_file", path="money.py", old="    return int(t[:1])", new="    return int(t[:2])")),
        turn(text="Done."), turn(call("run", command="python3 app.py")), turn(text="Checked.")])
    task, bad, look, change, good = a.steps.values()
    assert bad["state"] == "bad" and good["state"] == "ok"
    assert look["from"] == [bad["id"]] and change["from"] == [look["id"], bad["id"]] and good["from"] == [change["id"]]
    assert len(asked) == 3 and events[-1]["event"] == "idle"
    again = Agent(project, tmp_path / "home", lambda *x, **k: None, lambda **q: "no")  # the app was closed
    assert again.undo(change["id"]) == "" and (project / "money.py").read_text() == before
    assert again.undo(change["id"])


def test_no_means_no(project, tmp_path):
    before = (project / "money.py").read_text()
    a, _, _ = agent(project, tmp_path, [turn(call("write_file", path="new.py", content="x = 1\n")), turn(call("edit_file", path="money.py", old="[:1]", new="[:2]")), turn(text="Fine.")], "no")
    assert not (project / "new.py").exists() and (project / "money.py").read_text() == before


@pytest.mark.parametrize("path", ["../secret", "/etc/passwd", "link/secret"])
def test_stays_inside(project, tmp_path, path):
    (tmp_path / "secret").write_text("x")
    (project / "link").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(T.ToolError):
        T.read_file(project, path)
    with pytest.raises(T.ToolError):
        T.written(project, path, "x")


def test_edit_is_kind_to_small_models(project):
    assert "[:2]" in T.edited(project, "money.py", "2:     return int(t[:1])", "2:     return int(t[:2])")[2]
    with pytest.raises(T.ToolError, match="closest"):
        T.edited(project, "money.py", "return int(t[:9])", "x")
    (project / "win.txt").write_bytes(b"a\r\nb\r\n")
    assert T.edited(project, "win.txt", "a\nb", "a\nc")[2] == "a\r\nc\r\n"


def test_calls_without_marker():
    assert loose_calls('I look.\n```json\n{"name": "read_file", "arguments": {"path": "a.py"}}\n```')[0]["function"]["name"] == "read_file"
    assert loose_calls('[{"name": "run", "parameters": {"command": "ls"}}]')
    assert not loose_calls('{"name": "read_file", "arguments": {"path": "a"}} is how a call looks.') and not loose_calls('{"name": "rm", "arguments": {}}')


@pytest.mark.skipif(not T.boxed(), reason="needs bubblewrap")
def test_box(project, tmp_path):
    (tmp_path / "outside").write_text("x")
    assert T.run(project, "touch /usr/x")[0] != 0
    assert T.run(project, "ls ~/.ssh")[0] != 0
    assert T.run(project, "python3 -c \"import socket; socket.create_connection(('1.1.1.1', 53), 2)\"")[0] != 0
    assert T.run(project, "echo hi > made && cat made") == (0, "hi") and (project / "made").exists()
    assert T.run(project, "sleep 9", timeout=0.3)[0] is None


def test_shortens_before_the_context_is_full(project, tmp_path):
    a = Agent(project, tmp_path / "h", lambda *x, **k: None, lambda **q: "yes")
    a.msgs = [{"role": "system", "content": "s"}] + [{"role": "tool", "tool_call_id": str(i), "content": "x" * 3000} for i in range(20)]
    a.shorten(7000, 8192)
    assert a.msgs[1]["content"] != a.msgs[-1]["content"] and len(a.msgs) == 21


def test_new_project_and_chats(project, tmp_path, monkeypatch):
    from atelier.config import DEFAULTS
    from atelier.euler.studio import Refused
    from atelier.volta import studio
    monkeypatch.setattr("atelier.euler.studio.data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(studio, "HOME", lambda: tmp_path / "Hokusai")
    said = []
    v = studio.Volta(DEFAULTS, lambda event, **d: said.append({"event": event, **d}))
    v.create("quiz game")
    p = next(e for e in said if e["event"] == "project")
    assert (tmp_path / "Hokusai" / "quiz game").is_dir() and p["empty"] and p["chats"] == []
    for bad in ("quiz game", "../x", "a/b", "", ".."):
        with pytest.raises(Refused):
            v.create(bad)
    for order in ("first", "second"):
        v.open_project(str(project), new=True)
        v.agent.work(order, lambda msgs, **k: turn(text="ok"), 8192)
    chats = v.chats(project.resolve())
    assert [c["title"] for c in chats] == ["second", "first"]
    v.open_project(str(project), chat=chats[1]["id"])
    assert v.agent.steps["t1"]["title"] == "first" and len(v.agent.msgs) == 3
    assert v.recent()[0]["last"] == "second"
    said.clear()
    v.working, v.asked = True, {"id": "q9", "text": "?", "diff": ""}
    v.show()  # the page was loaded again while Volta waits for an answer
    assert said[0]["working"] and said[0]["chat"] == chats[1]["id"] and said[-1]["event"] == "ask"


def test_stop_while_loading(project, tmp_path, monkeypatch):
    import threading
    from atelier.config import DEFAULTS
    from atelier.server import ServerError
    from atelier.volta import studio
    monkeypatch.setattr("atelier.euler.studio.data_dir", lambda: tmp_path / "data")
    said, ended = [], threading.Event()
    v = studio.Volta(DEFAULTS, lambda event, **d: said.append(event))
    v.open_project(str(project))
    said.clear()

    class Slow:
        def stop(self):
            ended.set()

    def load(name):
        assert said == ["task"]  # the order is visible before the model is there
        v.loading = Slow()
        v.stop.set()
        assert ended.wait(3)
        raise ServerError("gone")
    monkeypatch.setattr(v, "load", load)
    v.task("hello", "m", "ask")
    assert said == ["task", "say", "idle"] and not v.working and not v.agent.msgs
