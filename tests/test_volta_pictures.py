"""Pictures in Volta: checked, kept with the chat, and only handed to a model that can see."""

import base64
import io

import pytest
from PIL import Image

from atelier.volta.agent import Agent
from atelier.volta.pictures import store
from atelier.volta.studio import Volta
from atelier.volta.tools import ToolError
from tests.test_volta import project, turn  # noqa: F401


def picture(kind="PNG", size=(40, 30)):
    b = io.BytesIO()
    Image.new("RGB", size, "red").save(b, kind)
    return f"data:image/{kind.lower()};base64," + base64.b64encode(b.getvalue()).decode()


@pytest.mark.parametrize("bad", ["", "data:text/html;base64,PGI+", "data:image/png;base64,aGFsbG8=", "file:///etc/passwd", picture("JPEG").replace("jpeg", "png"), picture(size=(5000, 2))])
def test_no_other_files(tmp_path, bad):
    with pytest.raises(ToolError):
        store(tmp_path, "t1", [{"data": bad}])
    assert not list(tmp_path.iterdir())


def test_a_picture_reaches_a_model_with_eyes(project, tmp_path):  # noqa: F811
    events, seen = [], []
    a = Agent(project, tmp_path / "home", lambda event, **d: events.append({"event": event, **d}), lambda **q: "no")
    chat = lambda msgs, **k: seen.append(msgs) or turn(text="A red area.")  # noqa: E731
    a.eyes = True
    a.begin("What is this?", [{"data": picture(), "thumb": picture("JPEG")}])
    a.work(None, chat, 8192)
    kinds = [p["type"] for p in seen[0][-1]["content"]]
    assert kinds == ["image_url", "text"] and seen[0][-1]["content"][0]["image_url"]["url"] == picture()
    assert next(e for e in events if e["event"] == "task")["pictures"] == [picture("JPEG")]
    again = Agent(project, tmp_path / "home", lambda *x, **k: None, lambda **q: "no")  # the chat is opened again, now with a model without eyes
    again.work("And now?", chat, 8192)
    first = next(m for m in seen[-1] if m["role"] == "user")
    assert isinstance(first["content"], str) and "cannot see it" in first["content"] and "images" not in first
    again.msgs += [{"role": "assistant", "content": "x"}] * 8
    again.shorten(8000, 8192)
    assert not any(m.get("images") for m in again.msgs)


def test_a_model_without_eyes_says_so(project, tmp_path, monkeypatch):  # noqa: F811
    from atelier.config import load_config
    from atelier.euler.studio import Refused
    v = Volta(load_config(), lambda *a, **k: None)
    monkeypatch.setattr(v, "folder", lambda root: tmp_path / "chats")
    v._models = [{"name": "blind"}, {"name": "sees", "mmproj": "/x"}]
    v.open_project(str(project))
    loaded = []
    monkeypatch.setattr(v, "ready", lambda name: loaded.append((name, v.eyes)))
    with pytest.raises(Refused):
        v.task("look", "blind", "ask", pictures=[{"data": picture()}])
    v.task("look", "sees", "ask", pictures=[{"data": picture()}])
    v.task("no picture", "blind", "ask")
    assert loaded == [("sees", True), ("blind", False)]
    v.close()
