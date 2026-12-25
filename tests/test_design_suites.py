"""Suite E (3D stage) and Suite F (SVG): renderers and graders, without a model."""

import pytest

from atelier import scene3d, vector
from atelier.graders import Outcome, get_grader
from atelier.tasks import load_tasks


def snowman() -> scene3d.Scene:
    sc = scene3d.Scene()
    sc.add_shape("sphere", 0, 0, 0, w=2, color="white")
    sc.add_shape("sphere", 0, 0, 1.8, w=1.5, color="white")
    sc.add_shape("sphere", 0, 0, 3.1, w=1.0, color="white")
    sc.add_shape("cone", 0.5, 0, 3.5, w=0.2, h=0.3, color="orange")
    sc.add_shape("sphere", 0.4, 0.2, 3.75, w=0.15, color="black")
    sc.add_shape("sphere", 0.4, -0.2, 3.75, w=0.15, color="black")
    return sc


def test_support_rules():
    sc = snowman()
    kinds = [sc.supported(s) for s in sc.shapes]
    assert kinds[:3] == ["ground", "on_shape", "on_shape"]
    assert kinds[3] == "attached"
    sc.add_shape("box", 5, 5, 3, w=1, color="blue")
    assert sc.supported(sc.shapes[-1]) == "floating"


def test_scene_errors():
    sc = scene3d.Scene()
    for bad in (dict(kind="torus"), dict(kind="box", color="gold"), dict(kind="box", x=99)):
        with pytest.raises(scene3d.SceneError):
            sc.add_shape(**{"x": 0, "y": 0, "z": 0, "w": 1, "color": "red", **bad})


def test_snowman_task_grades_high_and_render_works():
    task = next(t for t in load_tasks() if t.id == "scene.snowman")
    sc = snowman()
    g = get_grader(task)(task, Outcome(mock_state={"scene": sc.state(), "submitted": True}))
    assert g.score >= 90 and g.passed, g.details
    assert g.artifacts["png"].startswith(b"\x89PNG")
    # a pile of loose balls is not a snowman
    loose = scene3d.Scene()
    for i in range(3):
        loose.add_shape("sphere", i * 3, 0, 0, w=1, color="white")
    g2 = get_grader(task)(task, Outcome(mock_state={"scene": loose.state(), "submitted": True}))
    assert g2.score < 60


GOOD_ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
<rect width="100" height="100" rx="20" fill="#3b6fd1"/>
<circle cx="40" cy="42" r="16" fill="#ffd34d"/>
<path d="M30 72 a14 14 0 0 1 8-25 a18 18 0 0 1 34 4 a11 11 0 0 1 0 21 z" fill="white"/>
</svg>"""


def test_svg_weather_icon():
    task = next(t for t in load_tasks() if t.id == "svg.weather_icon")
    g = get_grader(task)(task, Outcome(content=f"Hier:\n```svg\n{GOOD_ICON}\n```"))
    assert g.score >= 90 and g.passed, g.details
    assert "svg" in g.artifacts and g.artifacts["png"].startswith(b"\x89PNG")
    assert get_grader(task)(task, Outcome(content="Ich kann keine Bilder.")).score == 0


def test_svg_unsafe_and_broken():
    assert vector.grade("<svg viewBox='0 0 10 10'><script>x</script><rect width='9' height='9'/></svg>", {})["score"] <= 30
    assert vector.grade("<!DOCTYPE a [<!ENTITY x 'y'>]><svg/>", {})["score"] == 0
    assert vector.grade("<svg><rect", {})["score"] == 0


def test_text_anchor_and_round_corners():
    def ink(body):
        img = vector.render(vector.load(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{body}</svg>'), 100).convert("L")
        xs = [x for y in range(100) for x in range(100) if img.getpixel((x, y)) < 128]
        return (min(xs) + max(xs)) / 2, img
    word = '<text x="50" y="60" font-size="20" {}>NOVA</text>'
    assert abs(ink(word.format('text-anchor="middle"'))[0] - 50) < 2
    assert abs(ink('<g text-anchor="middle">' + word.format("") + "</g>")[0] - 50) < 2
    assert ink(word.format(""))[0] > 60 and ink(word.format('text-anchor="end"'))[0] < 40
    _, img = ink('<rect x="10" y="10" width="80" height="80" rx="30" fill="#000"/>')
    assert img.getpixel((12, 12)) > 200 and img.getpixel((50, 12)) < 50


def test_svg_path_and_colors():
    polys = vector.path_polys("M0 0 L10 0 l0 10 H0 Z M20 20 q5 -10 10 0 t10 0 c 0 5 5 5 5 0 s 5 -5 5 0")
    assert len(polys) == 2 and polys[0][:3] == [(0, 0), (10, 0), (10, 10)]
    assert vector.color_family((255, 211, 77)) == "yellow"
    assert vector.color_family((250, 250, 250)) == "white"
    assert vector.color_family((110, 60, 30)) == "brown"
