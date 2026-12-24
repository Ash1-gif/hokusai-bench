"""Server beside a command, questions, notes for later chats, replace all."""

import sys

import pytest

from atelier.volta import tools as T
from tests.test_volta import agent, call, project, turn  # noqa: F401

unix = pytest.mark.skipif(sys.platform == "win32", reason="needs a shell")
GET = "python3 -c \"import urllib.request as u; print(u.urlopen('http://127.0.0.1:8765/app.py').read()[:10])\""


@unix
def test_a_server_runs_beside_the_command(project, tmp_path):  # noqa: F811
    a, _, asked = agent(project, tmp_path, [
        turn(call("run", command=GET, server="python3 -m http.server 8765 --bind 127.0.0.1")),
        turn(call("run", command="echo never", server="echo broken; exit 3")), turn(call("run", command="exit 4", server="python3 -m http.server 8766 --bind 127.0.0.1")), turn(text="Done.")])
    out = [m["content"] for m in a.msgs if m["role"] == "tool"]
    assert out[0].startswith("exit code 0") and "from money" in out[0] and "GET /app.py" in out[0]
    assert out[1].startswith("exit code 1") and "broken" in out[1] and "never" not in out[1]
    assert out[2].startswith("exit code 4")
    assert "http.server" in asked[0]["diff"]  # the user sees both commands
    assert T.run(project, GET)[0] != 0  # nothing is left


def test_question_and_notes(project, tmp_path):  # noqa: F811
    a, events, asked = agent(project, tmp_path, [turn(call("ask_user", question="Which?", choices=["A", "B"])), turn(call("remember", note="Use tabs.")),
                                                 turn(call("remember", note="No comments.")), turn(call("remember", note="Use tabs.")), turn(text="Done.")], "yes")
    assert asked[0]["choices"] == ["A", "B"] and asked[0]["open"] and next(e for e in events if e["event"] == "chose")["text"] == "yes"
    assert (project / "AGENTS.md").read_text() == "## Notes from Volta\n\n- Use tabs.\n- No comments.\n"
    assert all(q["once"] for q in asked) and len(asked) == 3 and "No comments." in a.system()


def test_replace_every_place(project, tmp_path):  # noqa: F811
    (project / "x.py").write_text("a = 1\nb = a\n")
    with pytest.raises(T.ToolError, match="set all"):
        T.edited(project, "x.py", "a", "c")
    assert T.edited(project, "x.py", "a", "c", True)[2] == "c = 1\nb = c\n"


@unix
def test_a_server_started_by_hand_gets_a_hint(project, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(T, "TIMEOUT", 1)
    a, _, _ = agent(project, tmp_path, [turn(call("run", command="sleep 30 & echo hi; wait")), turn(call("run", command="echo a 2>&1 && sleep 30")), turn(text="Done.")])
    out = [m["content"] for m in a.msgs if m["role"] == "tool"]
    assert "in the field server" in out[0] and "in the field server" not in out[1]
