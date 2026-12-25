"""Volta in the terminal: keys, the line, and what happens with an order. No real terminal and no model."""

import io
import queue
import threading
from types import SimpleNamespace

import pytest
from rich.console import Console

from atelier.volta import terminal as X
from atelier.volta.studio import Volta


def test_keys():
    assert list(X.keys("ab\x7f\r")) == [("text", "ab"), ("back", ""), ("enter", "")]
    assert list(X.keys("\x1b[A\x1bOB\x1b[1;5D\x1b")) == [("up", ""), ("down", ""), ("word left", ""), ("escape", "")]
    assert list(X.keys("\x1b[200~one\r\ntwo\x1b[201~\r")) == [("text", "one\ntwo"), ("enter", "")]  # a paste does not send
    assert list(X.keys("\x1b[99;9X")) == []  # unknown keys type nothing


def test_line():
    n = X.Line()
    for k in [("text", "größe two"), ("word back", ""), ("text", "x"), ("home", ""), ("delete", ""), ("end", ""), ("left", ""), ("text", "|")]:
        n.key(*k)
    assert n.text == "röße |x"
    assert n.take() == "röße |x" and n.text == ""
    n.key("up")
    assert n.text == "röße |x"
    n.key("down")
    assert n.text == ""


class Fake:
    def __init__(self, cfg, say):
        self.say, self.cfg, self.did, self.model, self.stop, self.size = say, cfg, [], None, threading.Event(), 0
        self.answers, self.agent = queue.Queue(), SimpleNamespace(steps={}, free={}, root=".")

    def wish(self):
        return 32768

    def at_once(self, cmd):
        self.did.append(cmd)


@pytest.fixture
def app():
    out = Console(file=io.StringIO(), width=80, height=30, highlight=False)
    a = X.App({}, out, None, "ask", "short", make=Fake)
    a.best = "m"
    return a


def typed(app, text):
    for k in X.keys(text):
        app.press(*k)


def seen(app):
    app.out.print(app)
    return app.out.file.getvalue()


def test_order_note_and_commands(app):
    typed(app, "repair it\r")
    assert app.todo.get_nowait() == {"op": "task", "text": "repair it", "model": None, "mode": "ask", "think": "short"}
    app.busy = "task"
    typed(app, "only the first\r")
    assert app.volta.did == [{"op": "note", "text": "only the first"}] and app.todo.empty()
    typed(app, "\x1b")
    assert app.volta.stop.is_set()
    app.busy = ""
    typed(app, "/think wave\r/edit\r/nothing\r")
    assert (app.think, app.mode) == ("long", "edit") and "no command /nothing" in seen(app)
    app.say("files", items=["src/main.rs", "app.py"])
    typed(app, "look at @main\t")
    assert app.line.text == "look at @src/main.rs "
    typed(app, "\x03/rev\t")
    assert app.line.text == "/review "


def test_questions(app):
    app.say("ask", id="q1", text="Run this?", diff="", once=False, choices=[], open=False)
    assert "Yes, and do not ask again" in seen(app)
    typed(app, "\x1b[B\r")
    assert app.volta.answers.get_nowait() == {"id": "q1", "value": "always"}
    app.say("ask", id="q2", text="Run this?", diff="", once=True, choices=[], open=False)
    typed(app, "x2")  # x means nothing here
    assert app.volta.answers.get_nowait() == {"id": "q2", "value": "no"}
    app.say("ask", id="q3", text="Which?", diff="", once=True, choices=["A", "B"], open=True)
    typed(app, "neither\r")
    assert app.volta.answers.get_nowait() == {"id": "q3", "value": "neither"}


def test_the_answer_appears_once(app):
    for t in ("One", "One [red]two"):
        app.say("say", text=t)
        app.say("pace", phase="write", rate=20.0, name="", seconds=1, tokens=3)
    app.say("call", id="c1", name="run", about="cargo test")
    app.say("used", id="c1", name="run", about="cargo test", result="bad", say="Failed", step="")
    app.say("spent", tokens=1200, rate=19.0, seconds=60, full=(8000, 32768))
    text = seen(app)
    assert text.count("One") == 1 and "[red]two" in text and "└ Failed" in text and "32k context, 24 % used" in text


def test_long_lines_stay_one_line(app):
    app.diff("+" + "x" * 200, 5)
    assert app.out.file.getvalue().count("\n") == 1 and "…" in app.out.file.getvalue()


def test_context(tmp_path, monkeypatch):
    v = Volta.__new__(Volta)
    v.root, v.model, v.size, v.wished, said = tmp_path, None, 0, -1, []
    v.say = lambda e, **d: said.append((e, d))
    monkeypatch.setattr(Volta, "usable", lambda self: [{"name": "m", "rooms": [{"size": s, "need_mb": 1, "fits": s < 100_000} for s in (16384, 32768, 65536, 131072)]}])
    v.fit("m")
    assert v.wish() == v.ctx == 32768
    v.choose(131072)
    v.fit("m")
    assert v.ctx == 65536 and said[-1][0] == "notice"
    v.choose(0)
    v.fit("m")
    assert v.ctx == 65536 and v.wish() == 0
    v.model, v.size, v.ctx = "m", 65536, 1
    v.fit("m")
    assert v.ctx == 1  # it runs with this wish already


def test_every_event_can_be_shown(app):
    """An error in one of them would end the order."""
    app.volta.agent.steps["s1"] = {"id": "s1", "diff": "@@ -1 +1 @@\n-a\n+b"}
    for e, d in [("project", {"name": "p"}), ("task", {"id": "t1", "text": "do it"}), ("status", {"phase": "load", "model": "m"}), ("status", {"phase": "think"}), ("say", {"text": "It **writes** " * 40}), ("pace", {"phase": "write", "rate": 20.0}), ("tail", {"id": "s1", "text": "a\nb"}), ("tail", {"text": ""}),
                 ("call", {"id": "c1", "name": "x__y", "about": ""}), ("used", {"id": "c1", "name": "x__y", "about": "", "result": "ok", "say": "", "step": "s1", "pictures": ["p"]}),
                 ("plan", {"parts": ["a", "b"], "done": 1}), ("notice", {"message": "n"}), ("error", {"message": "[/] e"}), ("changed", {"id": "t1", "files": ["a"], "count": 1}), ("ideas", {"items": ["one"]}),
                 ("spent", {"tokens": 5, "rate": None}), ("mcp", {"servers": [{"name": "b", "where": "uvx", "state": "bad", "say": "gone", "tools": []}], "found": [{"name": "f"}], "problem": "p", "does": "add"}),
                 ("ask", {"id": "q", "text": "?", "diff": "+x", "choices": [], "once": False, "wait": True}), ("settled", {"id": "q"}), ("idle", {}), ("memory", {"free_mb": 1})]:
        app.say(e, **d)
        for app.busy in ("task", ""):
            app.out.print(app)
    text = app.out.file.getvalue()
    assert "› do it" in text and "x: y" in text and "[/] e" in text and "+b" in text
    typed(app, "/help\r/stats\r")
    assert "/update" in app.out.file.getvalue()


def test_lists_to_choose_from(app, monkeypatch):
    models = [{"name": n, "fits": True, "sees": False, "need_mb": 1000, "rooms": [{"size": 16384, "need_mb": 1, "fits": True}, {"size": 65536, "need_mb": 2, "fits": True}]} for n in ("qwen", "gemma", "ornith")]
    app.volta.usable = lambda: models
    app.volta.sizes = []
    app.volta.choose = app.volta.sizes.append
    app.best = "qwen"
    app.volta.best = lambda: "qwen"
    typed(app, "/mo")
    assert "› /model" in seen(app)
    typed(app, "\r\x1b[B")  # Enter takes the marked command, down goes to the next model
    assert "›  2  Gemma" in seen(app) and "recommended" in seen(app)
    typed(app, "\r")
    assert app.model == "gemma" and not app.menu
    typed(app, "/model\rorn\r")  # typing searches
    assert app.model == "ornith"
    typed(app, "/think\r3")
    assert app.think == "long"
    typed(app, "/context\r\x1b[A\r")  # from the first line up: the last one
    typed(app, "/context\r1")
    assert app.volta.sizes == [65536, 0]
    typed(app, "/model\r\x1b")
    assert not app.menu and not app.over
    app.say("mcp", servers=[{"name": "blender", "where": "uvx", "state": "off", "say": "", "tools": []}], found=[])
    typed(app, "\r")
    assert app.todo.get_nowait() == {"op": "mcp", "do": "switch", "name": "blender", "on": True}


def test_suggestions(app):
    typed(app, "/\x1b[B\x1b[B\t")
    assert app.line.text == list(X.COMMANDS)[2] + " "
    typed(app, "\x03")
    app.say("files", items=["a.py", "ab.py"])
    typed(app, "see @a\x1b[B\r")
    assert app.line.text == "see @ab.py " and app.todo.empty()
    typed(app, "\r\x1b[A\r")  # from the history, Enter sends it as it is
    assert [app.todo.get_nowait()["text"] for _ in "12"] == ["see @ab.py"] * 2
    app.say("ideas", items=["one", "two"])
    typed(app, "\t\t")
    assert app.line.text == "two"
    typed(app, "\x1b[Z")
    assert app.mode == "edit" and app.volta.agent.free["change"] and app.line.text == "two"
    typed(app, "\x1b[Z")
    assert app.mode == app.volta.agent.mode == "auto"
    typed(app, "\x1b[Z")
    assert app.mode == "plan"
    typed(app, "\x1b[Z")
    assert app.mode == "ask" and not app.volta.agent.free["change"]


def test_clear_leaves_nothing(app):
    app.say("spent", tokens=5, rate=None, full=(10, 100))
    app.say("ideas", items=["one"])
    typed(app, "/clear\r")
    assert app.wipe["new"]
    app.say("project", name="p")
    assert not app.ideas and app.total == {"orders": 0, "tokens": 0, "seconds": 0, "full": None}


def test_readable_names_and_what_fits_first(app):
    assert X.readable("qwen4-35b-a3b-ud-iq2_s") == ("Qwen4 35B A3B", "IQ2_S") and X.readable("gptoss")[0] == "GPT OSS 20B"
    app.volta.usable = lambda: [{"name": n, "fits": f, "sees": False, "need_mb": 20480, "rooms": []} for n, f in (("qwen4-35b-ud-q2_k", False), ("qwen4-35b-ud-q3_k", False), ("lfm2.5-8b", True))]
    app.volta.best = lambda: "lfm2.5-8b"
    app.best = "lfm2.5-8b"
    typed(app, "/model\r")
    assert [x[0] for x in app.menu["items"]] == ["LFM2.5 8B", "Qwen4 35B Q2_K", "Qwen4 35B Q3_K"] and app.menu["pick"] == 0
    typed(app, "2")
    assert app.model is None and "needs about 20 GB" in seen(app)


def test_a_list_waits_for_the_models(app):
    app.best = X.LOOKING
    typed(app, "/model\r")
    assert app.later == "/model" and "Looking for the models" in seen(app)
    app.volta.best, app.volta.usable = lambda: "qwen", lambda: [{"name": "qwen", "fits": True, "sees": False, "need_mb": 1, "rooms": []}]
    app.todo.put(None)
    app.work(None)
    assert app.menu["items"][0][0] == "Qwen"


def test_a_plan_opens_a_choice(app):
    parts = [{"title": "One", "todo": "do", "check": "true", "state": "done", "note": ""}, {"title": "Two", "todo": "", "check": "", "state": "open", "note": ""}]
    typed(app, "/plan build it all\r")
    assert app.todo.get_nowait()["mode"] == "plan"
    app.say("proposal", id="t1", goal="g", parts=parts, state="wait")
    typed(app, "\r")
    assert app.todo.get_nowait() == {"op": "task", "text": "", "plan": {}, "model": None, "mode": "auto", "think": "short"} and app.mode == "auto"
    app.busy = "task"
    app.say("proposal", id="t1", goal="g", parts=parts, state="run")
    app.say("task", id="t2", text="Two", part=[2, 2])
    assert "part 2 of 2" in seen(app) and "Part 2 of 2  Two" in seen(app)
    app.say("proposal", id="t1", goal="g", parts=parts, state="stopped")
    assert not app.menu and app.later_menu[1][2][0] == "Leave out the next part"
