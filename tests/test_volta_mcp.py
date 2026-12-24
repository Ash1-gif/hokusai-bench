"""MCP tools in Volta, with a real small server as a second process."""

import json
import socket
import subprocess
import sys
import textwrap
import time

import pytest

from atelier.volta.agent import Agent
from atelier.volta import mcp as M
from atelier.volta.mcp import Servers
from atelier.volta.tools import ToolError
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
def says_error() -> str:
    "Fails, but only in words"
    return "Error executing code: no\\nline two"
@s.tool()
def look():
    "A picture"
    import io
    from PIL import Image as P
    from mcp.types import ImageContent, TextContent
    import base64
    b = io.BytesIO(); P.new("RGBA", (2000, 1000), (255, 0, 0, 255)).save(b, "PNG")
    return [TextContent(type="text", text="frame 1"), ImageContent(type="image", data=base64.b64encode(b.getvalue()).decode(), mimeType="image/png")]
@s.tool()
def slow(seconds: float) -> str:
    "Takes its time"
    import time
    time.sleep(seconds); return "late"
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
        "demo": {"command": sys.executable, "args": [str(tmp_path / "srv.py")]}, "gone": {"command": "no-such-program-here"}, "web": {"url": "http://example.org"}}}))
    return Servers(tmp_path / "mcp.json", said.append)


def test_tools_of_another_program(project, tmp_path):  # noqa: F811
    said, events, asked = [], [], []
    s = servers(tmp_path, said)
    try:
        s.start()
        assert set(s.where) == {"demo__add", "demo__note", "demo__fail", "demo__slow", "demo__says_error", "demo__look"} and len(said) == 2
        a = Agent(project, tmp_path / "home", lambda event, **d: events.append({"event": event, **d}), lambda **q: asked.append(q) or "always")
        a.others, seen = s, []
        it = iter([turn(call("demo__add", a=2, b=40)), turn(call("demo__note", path=str(project / "made.txt"))), turn(call("demo__fail")), turn(text="Done.")])
        a.work("add", lambda msgs, tools, **k: seen.append(tools) or next(it), 8192)
        assert any(t["function"]["name"] == "demo__add" for t in seen[0])
        answers = [m["content"] for m in a.msgs if m["role"] == "tool"]
        assert "42" in answers[0] and answers[2].startswith("error: ")
        assert len(asked) == 1 and "not locked in" in asked[0]["text"]  # once per server and session
        assert s.call("demo__says_error", {}, lambda: False) == (False, "Error executing code: no\nline two")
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


def test_what_the_user_pastes():
    p = M.parse
    assert p("npx -y @modelcontextprotocol/server-memory") == {"memory": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-memory"]}}
    assert p("KEY=a uvx mcp-server-git --repo 'my dir'") == {"git": {"command": "uvx", "args": ["mcp-server-git", "--repo", "my dir"], "env": {"KEY": "a"}}}
    assert p("https://mcp.example.com/mcp", keys="Authorization: Bearer x=1") == {"example": {"url": "https://mcp.example.com/mcp", "headers": {"Authorization": "Bearer x=1"}}}
    whole = '{"mcpServers": {"a": {"command": "x"}, "b": {"url": "https://b.org"}}}'
    assert set(p(whole)) == set(p(whole[1:-1] + ",")) == {"a", "b"}
    assert p('{"command": "x"}', "mine", "K=1") == {"mine": {"command": "x", "env": {"K": "1"}}}
    for bad in ("", "{", "[1]", '{"a": 1}', "npx 'open", "http://example.org/mcp", '{"command": "x"}', "A=1"):
        with pytest.raises(ToolError):
            p(bad)
    assert p("http://127.0.0.1:9/mcp") and p("http://192.168.0.4/mcp", "home")


def test_add_switch_remove(tmp_path):
    s = Servers(tmp_path / "volta" / "mcp.json", lambda t: None)
    s.add("no-such-program-here --x", "one", "TOKEN=very-secret")
    assert (tmp_path / "volta/mcp.json").stat().st_mode & 0o077 == 0 or sys.platform == "win32"
    with pytest.raises(ToolError):
        s.add("other", "one")
    try:
        s.start()
        [one] = s.shown()
        assert one["state"] == "bad" and "not found" in one["say"] and one["keys"] == ["TOKEN"] and "very-secret" not in json.dumps(one)
        s.switch("one", False)
        s.start()
        assert s.shown()[0]["state"] == "off"
        s.switch("one", True)
        assert M.config(s.path)["one"]["env"] == {"TOKEN": "very-secret"}
        s.remove("one")
        assert s.shown() == []
    finally:
        s.close()


def test_servers_of_other_programs_without_their_keys(tmp_path, monkeypatch):
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"account": "private", "mcpServers": {"a": {"command": "npx", "args": ["a"], "env": {"API": "hidden-1"}}, "b": {"url": "https://b.org/mcp?x=hidden-2"},
                                                                  "c": {"command": "x", "args": ["--token", "hidden-3"]}, "d": {"url": "https://d.org/mcp"}, "had": {"command": "y"}}}))
    monkeypatch.setattr(M, "places", lambda: {"Claude Code": f, "Cursor": tmp_path / "none.json"})
    got = M.found({"had": 1})
    assert [(g["name"], g["needs"]) for g in got] == [("a", ["API"]), ("d", [])]
    assert "hidden" not in json.dumps(got) and "private" not in json.dumps(got)


def test_a_server_with_a_web_address(tmp_path):
    import mcp.server
    new = hasattr(mcp.server, "MCPServer")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    run = f's.run("streamable-http", port={port})' if new else f's.settings.port = {port}; s.run("streamable-http")'
    (tmp_path / "w.py").write_text(textwrap.dedent(SERVER.replace("{server}", "MCPServer" if new else "FastMCP").replace("s.run()", run)))
    p = subprocess.Popen([sys.executable, str(tmp_path / "w.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    s = Servers(tmp_path / "mcp.json", lambda t: None)
    try:
        for _ in range(100):
            with socket.socket() as sock:
                if not sock.connect_ex(("127.0.0.1", port)):
                    break
            time.sleep(0.1)
        s.add(f"http://127.0.0.1:{port}/mcp", "web")
        s.start()
        assert s.shown()[0]["state"] == "ok" and s.web("web") and s.call("web__add", {"a": 2, "b": 3}, lambda: False) == (True, "5")
    finally:
        s.close()
        p.kill()
        p.wait()


def test_a_silent_server_does_not_hold_the_user(project, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(M, "QUIET", 0.3)
    monkeypatch.setattr(M, "DOUBT", 0.6)
    s = servers(tmp_path, [])
    try:
        s.start()
        for seconds, reply, want in ((1.5, lambda q: "yes", "late"), (30, lambda q: "no", "did not want to wait"), (1.5, lambda q: [time.sleep(0.05) for _ in iter(q["until"], True)] and "", "late")):
            events, asked = [], []
            a = Agent(project, tmp_path / "home", lambda event, events=events, **d: events.append((event, d)), lambda asked=asked, reply=reply, **q: asked.append(q) or (reply(q) if q.get("wait") else "always"))
            a.others = s
            a.begin("x")
            assert want in a.use("demo__slow", {"seconds": seconds})
            assert [bool(q.get("wait")) for q in asked] == [False, True]
            if seconds < 2:
                assert any(e == "tail" and "No answer from demo yet" in d["text"] for e, d in events)
    finally:
        s.close()


def test_a_question_that_settles_itself(tmp_path):
    from atelier.config import load_config
    from atelier.volta.studio import Volta
    said = []
    v = Volta(load_config(), lambda e, **d: said.append((e, d)))
    t0 = time.monotonic()
    assert v.ask(id="q1", text="?", wait=True, until=lambda: time.monotonic() - t0 > 0.3) == ""
    assert said[-1] == ("settled", {"id": "q1"}) and v.asked is None
    v.close()


@pytest.mark.parametrize("can", [True, False])
def test_the_model_gets_the_picture_of_a_tool(project, tmp_path, can):  # noqa: F811
    s, events, sent, opened = servers(tmp_path, []), [], [], []
    try:
        s.start()
        a = Agent(project, tmp_path / "home", lambda e, **d: events.append((e, d)), lambda **k: "always", lambda: False)
        a.others, a.open_eyes = s, lambda server: opened.append(server) or can
        answers = iter([turn(call("demo__look")), turn(call("demo__look")), turn(text="It is red.")])

        def chat(msgs, **k):
            sent.append(msgs)
            return next(answers)
        a.work("look", chat, 32768)
        used = [d for e, d in events if e == "used"]
        assert used[0]["result"] == "ok" and used[0]["pictures"][0].startswith("data:image/jpeg;base64,") and len(used[0]["pictures"][0]) < 90_000
        last = sent[1][-1]
        if can:
            assert opened == ["demo"]  # loaded again only once
            assert last["role"] == "user" and last["content"][0]["type"] == "image_url" and sent[1][-2]["role"] == "tool"
            assert len(json.dumps(sent[1])) < 200_000  # made smaller
        else:
            assert last["role"] == "tool" and "cannot see" in last["content"]
    finally:
        s.close()
