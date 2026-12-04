import json
from pathlib import Path

from atelier.canvas.core import Canvas, CanvasError
from atelier.client import Completion
from atelier.graders import Outcome, get_grader
from atelier.mcp_bridge import run_mcp_task
from atelier.tasks import load_tasks
from test_pixel import GOOD

import pytest


def test_canvas_tools_roundtrip():
    c = Canvas()
    c.new_canvas(16, 16)
    c.ellipse(7.5, 7.5, 5, 5, "L")
    c.outline("K")
    c.mirror("x")
    grid = c.get_pixel_map()
    assert len(grid) == 16 and all(len(r) == 16 for r in grid)
    assert c.check()["score"] > 60
    with pytest.raises(CanvasError):
        c.draw_pixels([{"x": 0, "y": 0, "color": "Z"}])
    c.layers("add")
    c.rect(0, 0, 2, 2, "R")
    c.frames_tool("add")
    assert c.export("gif")[:3] == b"GIF"
    assert c.export("spritesheet")[:4] == b"\x89PNG"


class FakeClient:
    def __init__(self):
        self.turn = 0
        self.tool_names = None

    def chat(self, msgs, tools=None, **kw):
        self.turn += 1
        self.tool_names = [t["function"]["name"] for t in tools]
        if self.turn == 1:
            return Completion(tool_calls=[{"id": "a", "type": "function", "function": {
                "name": "new_canvas", "arguments": json.dumps({"width": 16, "height": 16})}}])
        if self.turn == 2:
            return Completion(tool_calls=[{"id": "b", "type": "function", "function": {
                "name": "draw_pixel_map", "arguments": json.dumps({"grid": GOOD})}},
                {"id": "c", "type": "function", "function": {"name": "check", "arguments": "{}"}}])
        if self.turn == 3:
            return Completion(tool_calls=[{"id": "d", "type": "function", "function": {
                "name": "submit_work", "arguments": "{}"}}])
        return Completion(content="fertig")


def test_local_model_draws_over_mcp(tmp_path):
    task = next(t for t in load_tasks() if t.id == "canvas.water_sprite")
    client = FakeClient()
    loop, trace, grid = run_mcp_task(client, [{"role": "user", "content": "x"}], task.tools, tmp_path, "test",
                                     max_steps=6, max_tokens=100, temperature=0.6, seed=1, reasoning="off",
                                     deadline=1e18)
    assert "draw_pixel_map" in client.tool_names and "get_inventory" not in client.tool_names
    assert grid == GOOD
    assert (tmp_path / "submitted.png").exists()
    assert all(t["valid"] for t in trace)
    outcome = Outcome(mock_state={"grid": grid, "submitted": True})
    g = get_grader(task)(task, outcome)
    assert g.passed and g.score >= 90
