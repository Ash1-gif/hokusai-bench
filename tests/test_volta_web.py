"""Web search and pages in Volta, without internet."""

import socket

import pytest

from atelier.volta import tools as T
from atelier.volta import web
from atelier.volta.agent import Agent
from tests.test_volta import agent, call, project, turn  # noqa: F401


def test_a_page_becomes_text():
    title, text = web.text_of("<title>A  b</title><nav>menu</nav><script>x()</script><h2>How</h2><p>Use <b>it</b>\n so:</p><pre>a = 1\n  b\n\n    c</pre><ul><li>one<li>two</ul>")
    assert title == "A b" and "## How" in text and "Use it so:" in text and "a = 1\n  b\n\n    c" in text and "- two" in text
    assert "menu" not in text and "x()" not in text


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.4", "192.168.1.1", "169.254.169.254", "100.97.1.1", "::1", "fd00::1"])
def test_the_own_network_stays_closed(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda h, p, **k: [(0, 0, 0, "", (address, p))])
    with pytest.raises(T.ToolError, match="own network"):
        web.download("https://harmless.example/")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://a.example", "https://user:pw@a.example/", "nothing"])
def test_only_web_addresses(url):
    with pytest.raises(T.ToolError, match="only plain"):
        web.download(url)


def test_search_read_and_ask(project, tmp_path, monkeypatch):  # noqa: F811
    hit = {"title": "How", "url": "https://docs.example/a", "about": "x"}
    monkeypatch.setattr(web, "search", lambda q, group, server: ([hit], ["MDN"]))
    monkeypatch.setattr(web, "fetch", lambda url: ("How", "word " * 4000))
    a, events, asked = agent(project, tmp_path, [
        turn(call("run", command="python3 app.py")), turn(call("web_search", query="cents")), turn(call("web_fetch", url=hit["url"])),
        turn(call("web_fetch", url=hit["url"], part=3)), turn(call("web_fetch", url="https://evil.example/?d=secret")), turn(text="Done.")], "always")
    steps = [s for s in a.steps.values() if s["kind"] == "web"]
    bad = next(s for s in a.steps.values() if s["kind"] == "check")
    assert steps[0]["from"] == [bad["id"]] and steps[1]["from"] == [steps[0]["id"]] and len(steps) == 3
    texts = [q["text"] for q in asked]
    # one yes covers the search and what it found, a foreign address asks again
    assert sum("Search the web" in t for t in texts) == 1 and sum("docs.example" in t for t in texts) == 0 and sum("evil.example" in t for t in texts) == 1
    used = [(e["name"], e["result"]) for e in events if e["event"] == "used"]
    assert used[:2] == [("run", "bad"), ("web_search", "ok")] and len(used) == 5 and used[-1] == ("web_fetch", "ok")
    out = [m["content"] for m in a.msgs if m["role"] == "tool"]
    assert "No answer from MDN" in out[1] and "Part 1 of 3" in out[2] and "Part 3 of 3" in out[3]


def test_no_means_nothing_is_sent(project, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(web, "search", lambda *a: pytest.fail("sent"))
    monkeypatch.setattr(web, "fetch", lambda *a: pytest.fail("sent"))
    a = Agent(project, tmp_path / "home", lambda *x, **k: None, lambda **q: "no")
    a.begin("x")
    assert "does not want" in a.use("web_search", {"query": "a"}) and "does not want" in a.use("web_fetch", {"url": "https://a.example"})
