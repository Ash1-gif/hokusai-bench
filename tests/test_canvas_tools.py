"""Canvas feedback that helps local models draw: padding, hints, palettes, task selection."""

from atelier import pixel
from atelier.canvas.core import Canvas
from atelier.config import load_config
from atelier.tasks import load_tasks, select


def test_draw_pixel_map_pads_and_reports():
    c = Canvas()
    c.new_canvas(4, 4)
    out = c.draw_pixel_map(["KK", "KKKK", "KKKKKK"])
    assert c.get_pixel_map() == ["KK..", "KKKK", "KKKK", "...."]
    assert "Zeile 0" in out["adjusted"] and "Zeile 2" in out["adjusted"]


def test_draw_pixel_map_accepts_text_and_hints():
    c = Canvas()
    c.new_canvas(2, 2)
    assert "leer" in c.draw_pixel_map("..\n..")["hint"]
    c.draw_pixel_map("KB\nBK")
    assert "unverändert" in c.draw_pixel_map("KB\nBK")["hint"]


def test_monster_palette_and_shapes_reach_full_score():
    c = Canvas(palette=dict(pixel.get_palette("monster")))
    c.new_canvas(32, 32)
    c.ellipse(15.5, 17, 9, 8, "O")
    c.draw_pixels([{"x": 11, "y": 15, "color": "W"}, {"x": 12, "y": 15, "color": "K"}])
    c.mirror("x", "left")
    c.outline("K")
    assert c.check()["score"] >= 90


def test_select_by_task_prefix():
    tasks, _ = select(load_tasks(load_config()), "canvas.monster")
    assert len(tasks) == 5 and all(t.grader_args["palette"] == "monster" for t in tasks)
