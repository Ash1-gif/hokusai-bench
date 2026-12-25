"""A model load that gets stuck is stopped, room is made, and it starts once more."""

import json
import threading
from types import SimpleNamespace

import pytest

from atelier import loading
from atelier.config import DEFAULTS
from atelier.server import ServerError


def mem(shared):
    return {"free": 1, "available": 9000, "shared": shared, "swap_free": 5000, "gpu": 1, "pool": 9000}


def test_look():
    w = loading.Watch(None)
    assert not w.look(0, mem(100)) and not any(w.look(t, mem(5000)) for t in range(1, 12))
    assert w.look(12, mem(5000))
    assert not w.look(21, mem(300)) and not w.look(22, mem(5000)) and not w.look(26, mem(5000)) and w.look(27, mem(5000))


@pytest.mark.parametrize("stuck", [0, 1, 2])
def test_started(tmp_path, monkeypatch, stuck):
    from atelier.euler import studio
    monkeypatch.setattr("atelier.euler.studio.data_dir", lambda: tmp_path)
    monkeypatch.setattr(loading, "NOT_BEFORE_S", 0)
    monkeypatch.setattr(loading, "STUCK_S", 0)
    made, rooms, said = [], [], []
    monkeypatch.setattr(studio, "emit", lambda event, **d: said.append(d))
    monkeypatch.setattr(loading, "make_room", lambda stopped: rooms.append(1))

    class Server:
        def __init__(self):
            made.append(self)
            self.bad, self.end, self.n = len(made) <= stuck, threading.Event(), 0
            self.proc = SimpleNamespace(poll=lambda: None)

        def start(self):
            if self.bad and self.end.wait(3):
                raise ServerError("gone")

        def stop(self):
            self.end.set()

    def parts():
        made[-1].n += 1
        return mem(5000 if made[-1].bad and made[-1].n > 1 else 100)
    monkeypatch.setattr(loading, "parts", parts)
    watch = loading.Watch
    monkeypatch.setattr(loading, "Watch", lambda s, may_stop: watch(s, may_stop, every=0.01))
    st = studio.Studio(DEFAULTS)
    if stuck == 2:
        made_ok = Server.start
        monkeypatch.setattr(Server, "start", lambda self: made_ok(self) if len(made) == 1 else None)  # slow again: it may finish
    assert st.started("m", Server) is made[-1] and st.loading is None
    assert len(made) == 1 + bool(stuck) and len(rooms) == bool(stuck) and any(d.get("again") for d in said) == bool(stuck)
    lines = [json.loads(x) for x in (st.root / "loads.jsonl").read_text().splitlines()]
    assert [x["stuck"] for x in lines] == [True, False][-len(made):] and lines[-1]["ready"]
