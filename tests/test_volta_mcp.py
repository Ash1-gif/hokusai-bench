"""MCP tools in Volta, with a real small server as a second process."""

import json
import sys
import textwrap

from atelier.volta.agent import Agent
from atelier.volta.mcp import Servers
from tests.test_volta import call, project, turn  # noqa: F401

SERVER = """
import asyncio, os, sys
from mcp.server import {server} as S
s = S("demo")
@s.tool()
def add(a: int, b: int) -> int:
    "Add two numbers"
    return a + b
@s.tool()
def note(path: str) -> str:
    "Write a file"
    open(path, "w").write("x"); return "written"
@s.tool()
def fail() -> str:
    "Fails"
    raise ValueError("broken on purpose")
s.run()
"""


def servers(tmp_path, said):
    import mcp.server
    name = "MCPServer" if hasattr(mcp.server, "MCPServer") else "FastMCP"
    (tmp_path / "srv.py").write_text(textwrap.dedent(SERVER.replace("{server}", name)))
    (tmp_path / "mcp.json").write_text(json.dumps({"mcpServers": {
        "demo": {"command": sys.executable, "args": [str(tmp_path / "srv.py")]}, "gone": {"command": "no-such-program-here"}, "web": {"url": "https://example.org"}}}))
    return Servers(tmp_path / "mcp.json", said.append)


def test_tools_of_another_program(project, tmp_path):  # noqa: F811
    said, events, asked = [], [], []
    s = servers(tmp_path, said)
    try:
        s.start()
        assert set(s.where) == {"demo__add", "demo__note", "demo__fail"} and len(said) == 2
        a = Agent(project, tmp_path / "home", lambda event, **d: events.append({"event": event, **d}), lambda **q: asked.append(q) or "always")
        a.others, seen = s, []
        it = iter([turn(call("demo__add", a=2, b=40)), turn(call("demo__note", path=str(project / "made.txt"))), turn(call("demo__fail")), turn(text="Done.")])
        a.work("add", lambda msgs, tools, **k: seen.append(tools) or next(it), 8192)
        assert any(t["function"]["name"] == "demo__add" for t in seen[0])
        answers = [m["content"] for m in a.msgs if m["role"] == "tool"]
        assert "42" in answers[0] and answers[2].startswith("error: ")
        assert len(asked) == 1 and "not locked in" in asked[0]["text"]  # once per server and session
        steps = [x for x in a.steps.values() if x["kind"] == "tool"]
        assert [x["state"] for x in steps] == ["ok", "ok", "bad"] and steps[1]["touched"] == ["made.txt"]
        assert a.undo_order(a.order) == "" and not (project / "made.txt").exists()
    finally:
        s.close()
    assert not s.tools


def test_no_and_a_broken_file(project, tmp_path):  # noqa: F811
    said = []
    s = servers(tmp_path, said)
    try:
        s.start()
        a = Agent(project, tmp_path / "home", lambda *x, **k: None, lambda **q: "no")
        a.others = s
        a.begin("x")
        assert "did not allow" in a.use("demo__note", {"path": str(project / "made.txt")}) and not (project / "made.txt").exists()
    finally:
        s.close()
    (tmp_path / "mcp.json").write_text("{oops")
    s.start()
    assert "cannot be read" in said[-1] and not s.tools
