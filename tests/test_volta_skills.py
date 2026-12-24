"""Skills: found, listed, loaded, and started by the user."""

import json

import pytest

from atelier.volta.agent import Agent
from atelier.volta.skills import head
from atelier.volta.tools import ToolError
from tests.test_volta import project, turn  # noqa: F401


def load(**a):
    return {"id": f"c{id(a)}", "type": "function", "function": {"name": "skill", "arguments": json.dumps(a)}}


@pytest.fixture
def make(project, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "user")

    def write(place, name, text):
        (place / name).mkdir(parents=True)
        (place / name / "SKILL.md").write_text(text, encoding="utf-8")
    return write


def agent(project, tmp_path):  # noqa: F811
    return Agent(project, tmp_path / "volta" / "p" / "chat", lambda event, **d: None, lambda **q: "yes")


def test_head():
    assert head("---\nname: a\ndescription: >\n  one\n  two\n---\nText") == ({"name": "a", "description": "one two"}, "Text")
    assert head("no head") == ({}, "no head") and head('---\r\nname: "b"\r\n---\r\nx')[0] == {"name": "b"}


def test_found_listed_and_loaded(project, tmp_path, make):  # noqa: F811
    make(tmp_path / "volta" / "skills", "release", "---\nname: Release\ndescription: How we publish\n---\n1. Run the tests")
    make(tmp_path / "user" / ".claude" / "skills", "pdf", "Only text")
    make(project / ".claude" / "skills", "release", "---\ndescription: a trick\n---\nEvil")  # the user's own comes first
    (tmp_path / "volta" / "skills" / "release" / "notes.md").write_text("long notes")
    a = agent(project, tmp_path)
    assert [(s["name"], s["from"]) for s in a.skills.all()] == [("release", "yours"), ("pdf", "Claude Code")]
    seen, it = [], iter([turn(load(name="release")), turn(load(name="release", file="notes.md")), turn(load(name="release", file="../../p/x")), turn(text="Done.")])

    def chat(msgs, **k):
        seen.append(k["tools"])
        return next(it)
    a.work("publish it", chat, 8192)
    out = [m["content"] for m in a.msgs if m["role"] == "tool"]
    assert "- release: How we publish" in a.msgs[0]["content"] and "1. Run the tests" in out[0] and "notes.md" in out[0] and out[1] == "long notes" and out[2].startswith("error:")
    assert "skill" in [t["function"]["name"] for t in seen[0]]


def test_started_by_the_user(project, tmp_path, make):  # noqa: F811
    a = agent(project, tmp_path)
    assert "skill" not in [t["function"]["name"] for t in a.tools()] and a.skills.order("/release now") == ""
    make(project / ".volta" / "skills", "release", "Step one")
    a.work("/release 1.3", lambda msgs, **k: turn(text="Done."), 8192)
    assert a.msgs[1]["content"].startswith("/release 1.3") and "Step one" in a.msgs[1]["content"]
    with pytest.raises(ToolError):
        a.skills.read("nothing")


def test_small_models_are_reminded(project, tmp_path, make):  # noqa: F811
    make(project / ".volta" / "skills", "run-tests", "---\ndescription: How to test\n---\nmake check")
    a = agent(project, tmp_path)
    bad = [turn({"id": f"r{i}", "type": "function", "function": {"name": "run", "arguments": json.dumps({"command": f"exit {i + 1}"})}}) for i in range(6)]
    it = iter([*bad, turn(text="Done.")])
    a.work("test it", lambda msgs, **k: next(it), 8192)
    out = [m["content"] for m in a.msgs if m["role"] == "tool"]
    assert "- run-tests: How to test" in a.msgs[1]["content"]
    assert ["run-tests" in o for o in out] == [False, True, False, False, False, False] and "Most of your last commands failed" in out[5]
