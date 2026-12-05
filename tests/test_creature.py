"""Creature kit: every option renders, stays on the canvas, uses the palette and keeps a symmetric shape."""

import itertools

from atelier import pixel
from atelier.canvas import creature
from atelier.canvas.core import Canvas


def _shape_symmetry(grid):
    w = len(grid[0])
    same = sum((r[x] != ".") == (r[w - 1 - x] != ".") for r in grid for x in range(w))
    return same / (w * len(grid))


def test_every_option_renders_on_palette():
    for part, opts in creature.OPTIONS.items():
        for key, values in opts.items():
            for v in values:
                spec = {"body": {"shape": "round", "size": "m", "color": "B"}, "eyes": {"style": "shiny"}}
                spec.setdefault(part, {})[key] = v
                grid, _ = creature.render(spec)
                assert len(grid) == 32 and all(len(r) == 32 for r in grid)
                assert {c for r in grid for c in r} <= set(pixel.MONSTER_PALETTE), (part, v)


def test_shape_is_symmetric_without_tail():
    # ghost ends in a wisp to one side on purpose, like a tail
    shapes = [x for x in creature.OPTIONS["body"]["shape"] if x != "ghost"]
    for shape, head in itertools.product(shapes, ["none", "m"]):
        grid, _ = creature.render({"body": {"shape": shape, "color": "O"}, "head": {"size": head},
                                   "ears": {"style": "pointy"}, "eyes": {"style": "shiny"}})
        assert _shape_symmetry(grid) > 0.97, (shape, head)


def test_unknown_values_fall_back_with_note():
    grid, notes = creature.render({"body": {"shape": "triangle", "color": "Z"}, "wings": {}})
    assert grid and any("triangle" in n for n in notes) and any("wings" in n for n in notes)


def test_canvas_tool_scores_well():
    c = Canvas(palette=dict(pixel.MONSTER_PALETTE))
    c.new_canvas(32, 32)
    out = c.build_creature({"body": {"shape": "pear", "size": "s", "color": "O"}, "head": {"size": "l"},
                            "ears": {"style": "pointy", "inner": "Y"}, "eyes": {"style": "shiny"},
                            "tail": {"style": "flame"}, "pattern": {"style": "cheeks"}})
    grid = c.get_pixel_map()
    rules = pixel.grade_grid(grid, 32, 32, pixel.MONSTER_PALETTE, symmetry="shape")
    motif = pixel.grade_motif(grid, 32, 32, ["O", "Y", "R"])
    assert out["ok"] and rules.score >= 85 and motif.score >= 45


def _monster_grade(spec, task_id="canvas.monster_feuer"):
    from atelier.graders import Outcome, get_grader
    from atelier.tasks import load_tasks

    task = next(t for t in load_tasks() if t.id == task_id)
    c = Canvas(palette=dict(pixel.MONSTER_PALETTE))
    c.new_canvas(32, 32)
    c.build_creature(spec)
    trace = [{"name": "build_creature", "args": spec, "args_ok": True, "result": {"text": '{"ok": true}'}}]
    out = Outcome(tool_trace=trace, mock_state={"grid": c.get_pixel_map(), "submitted": True})
    return get_grader(task)(task, out)


def test_brief_features_separate_right_from_wrong_parts():
    fox = {"body": {"shape": "pear", "size": "s", "color": "O"}, "head": {"size": "m"},
           "ears": {"style": "pointy"}, "eyes": {"style": "shiny"}, "tail": {"style": "flame"}}
    blob = {"body": {"shape": "round", "size": "m", "color": "O"}, "eyes": {"style": "shiny"}}
    good, bad = _monster_grade(fox), _monster_grade(blob)
    assert good.extra["raster_parts"]["Merkmale"] == 40 and good.passed
    assert bad.extra["raster_parts"]["Merkmale"] == 0 and not bad.passed
    assert "Auftrags-Merkmale fehlen" in bad.details


def test_without_build_creature_features_are_marked_not_checkable():
    from atelier.graders import Outcome, get_grader
    from atelier.tasks import load_tasks

    task = next(t for t in load_tasks() if t.id == "canvas.monster_feuer")
    grid, _ = creature.render({"body": {"shape": "pear", "color": "O"}, "eyes": {"style": "shiny"}})
    g = get_grader(task)(task, Outcome(mock_state={"grid": grid, "submitted": True}))
    assert "Merkmale" not in g.extra["raster_parts"] and "nicht prüfbar" in g.details


def test_unset_fields_from_mcp_keep_defaults():
    # The MCP tool sends unset fields as None; "None" must not turn into color N (brown).
    s, notes = creature.normalize_spec({"body": {"shape": "pear", "size": "s", "color": "O"},
                                        "head": {"size": "m", "color": None}, "ears": {"style": "pointy", "color": None,
                                                                                         "inner": None}})
    assert s["head"]["color"] == "O" and s["ears"]["color"] == "O" and not notes


def test_new_parts_render_without_notes():
    spec = {"body": {"shape": "ghost", "color": "L"}, "head": {"size": "m"}, "snout": {"style": "beak"},
            "arms": {"style": "big_wings"}, "tail": {"style": "feather"}, "crest": {"style": "feathers"},
            "pattern": {"style": "mask", "color": "D"}, "extra": {"style": "halo", "color": "Y"}}
    grid, notes = creature.render(spec)
    assert not notes and sum(ch != "." for row in grid for ch in row) > 150
    for extra in ({"crest": {"style": "antennae"}, "extra": {"style": "shell"}}, {"crest": {"style": "crystals_back"}},
                  {"tail": {"style": "long"}}):
        grid, notes = creature.render({"body": {"shape": "wide"}, **extra})
        assert not notes and all(len(r) == 32 for r in grid)


def test_animal_faces_render():
    owl = {"body": {"shape": "oval", "size": "l", "color": "N"}, "eyes": {"style": "owl"}, "snout": {"style": "beak"},
           "crest": {"style": "feathers"}, "arms": {"style": "folded_wings"},
           "pattern": {"style": "facial_disc", "color": "W"}}
    grid, notes = creature.render(owl)
    assert not notes and sum(row.count("Y") for row in grid) >= 8  # two yellow owl eyes
    for snout in ("needle", "nose"):
        grid, notes = creature.render({"body": {"shape": "round"}, "snout": {"style": snout},
                                       "pattern": {"style": "chevrons", "color": "W"}})
        assert not notes


def test_mammal_parts_render():
    for spec in ({"crest": {"style": "antlers"}, "head": {"size": "m"}}, {"pattern": {"style": "bands", "color": "D"}},
                 {"arms": {"style": "long_arms"}}, {"arms": {"style": "claws"}},
                 {"pattern": {"style": "whiskers", "color": "D"}, "head": {"size": "m"}}):
        grid, notes = creature.render({"body": {"shape": "oval", "color": "N"}, **spec})
        assert not notes and len(grid) == 32


def test_mammal_scenes_on_48():
    # Parts that made hand-built mammals recognizable for the jury at 48x48 (docs/bestiarium.md).
    for spec in ({"arms": {"style": "long_arms"}, "extra": {"style": "branch"}, "head": {"size": "m", "color": "O"}},
                 {"snout": {"style": "pointed", "color": "S"}, "arms": {"style": "claws", "color": "S"},
                  "extra": {"style": "mound"}},
                 {"pattern": {"style": "bands", "color": "P"}, "snout": {"style": "pointed", "color": "S"},
                  "head": {"size": "s"}, "ears": {"style": "round"}}):
        grid, notes = creature.render({"body": {"shape": "round", "color": "N"}, **spec}, 48, 48)
        assert not notes and len(grid) == 48 and all(len(r) == 48 for r in grid)
    grid, _ = creature.render({"body": {"color": "B"}, "extra": {"style": "branch"}}, 48, 48)
    assert sum(r.count("G") for r in grid) >= 6  # leaves on the branch
    assert creature.normalize_spec({"extra": {"style": "mound"}})[0]["extra"]["color"] == "N"  # brown by default


def test_face_grows_with_canvas():
    spec = {"body": {"shape": "round", "color": "B"}, "eyes": {"style": "shiny"}}
    small, _ = creature.render(spec, 32, 32)
    big, _ = creature.render(spec, 48, 48)
    eyes = lambda g: sum(1 for y, r in enumerate(g) for x, c in enumerate(r)  # noqa: E731
                         if c == "K" and 0 < x < len(r) - 1 and r[x - 1] != "." and r[x + 1] != "." and g[y - 1][x] != ".")
    assert eyes(big) > eyes(small)


def test_grader_sees_both_eyes_on_48():
    from atelier import pixel

    for style in ("shiny", "big", "cute"):
        grid, _ = creature.render({"body": {"shape": "round", "color": "B"}, "eyes": {"style": style}}, 48, 48)
        g = pixel.grade_grid(grid, 48, 48, pixel.MONSTER_PALETTE)
        assert "keine zwei Augen" not in " ".join(g.notes), style
