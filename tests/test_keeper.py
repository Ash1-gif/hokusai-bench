"""Memory keeper: when a model may leave, and that an order always goes first."""

import queue
from types import SimpleNamespace

from atelier.config import DEFAULTS
from atelier.keeper import Keeper, decide


def test_decide():
    assert decide(True, 9999, 0, 10) is None and decide(True, 0, 11, 10) == "warn"
    assert decide(False, 599, 0, 10) is None and decide(False, 600, 0, 10) == "idle" and decide(False, 9e9, 0, 0) is None
    assert decide(False, 31, 11, 10) == "low" and decide(False, 5, 11, 10) is None and decide(False, 31, 3, 10) is None


def test_keeper(monkeypatch):
    free = [9000]
    monkeypatch.setattr("atelier.detect.system.mem_available_mb", lambda: free[0])
    monkeypatch.setattr("atelier.keeper.largest", lambda: [{"name": "browser", "mb": 3000}])
    owner, todo, said = SimpleNamespace(model=None, loading=None), queue.Queue(), []
    k = Keeper(owner, todo, lambda event, **d: said.append(d), DEFAULTS)
    t = k.used
    k.look(t + 9999)
    assert todo.empty()  # no model, nothing to do
    owner.model = "m"
    free[0] = 800
    with k.order("task"):
        for s in (0, 5, 11, 13):
            k.look(t + s)
    assert todo.empty() and sum(bool(d.get("low")) for d in said) == 1  # warned once, never unloaded during an order
    for s in (40, 42):
        k.look(k.used + s)
    cmd = todo.get_nowait()
    assert cmd == {"op": "unload", "why": "low"} and todo.empty()
    todo.put({"op": "task"})
    assert k.skip(cmd) and not k.skip(todo.get())
