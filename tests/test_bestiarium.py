import json
import random

import pytest

from atelier import bestiarium as bst

BRIEF = {"name": "Glimmo", "type": "Licht", "animal": "Motte", "habitat": "Alte Leuchttürme.",
         "look": "Runder Körper, große Fühler, leuchtende Flügel.", "signature": "Flügel wie Laternen",
         "main_color": "Y", "accent_color": "O", "lore": "Sammelt Licht. Teilt es nachts."}


def test_parse_brief_from_noisy_answer():
    text = "<think>hm</think>Hier:\n```json\n" + json.dumps(BRIEF) + "\n```"
    assert bst.parse_brief(text)["name"] == "Glimmo"
    with pytest.raises(Exception):
        bst.parse_brief(json.dumps({**BRIEF, "main_color": "Z"}))


def test_novelty_and_type_spread(tmp_path):
    con = bst.connect(tmp_path / "b.db")
    rng = random.Random(1)
    assert bst.novelty_problem(con, BRIEF) is None
    bst.save_brief(con, BRIEF, "m", 1)
    assert "Name" in bst.novelty_problem(con, {**BRIEF, "name": "glimmo"})
    assert "Motte" in bst.novelty_problem(con, {**BRIEF, "name": "Neu"})
    # Licht is filled, so the next type is one of the empty ones
    assert all(bst.pick_type(con, rng) != "Licht" for _ in range(20))
    assert "Glimmo" in bst.invent_prompt(con, "Eis", "Pinguin")


def test_artist_task_uses_the_profile():
    task = bst.artist_task({**BRIEF, "id": 1})
    assert "Glimmo" in task.prompt and "Auftrag: ein ganz eigenes" not in task.prompt
    assert task.grader_args["type_colors"] == ["O", "Y"]


def test_artist_task_with_jury_feedback():
    fb = {"points": 2, "recognizable": False, "seen": "ein blauer Ball", "reason": "keine Flügel"}
    task = bst.artist_task({**BRIEF, "id": 1}, fb)
    assert "Zweiter Versuch" in task.prompt and "keine Flügel" in task.prompt and "2/10" in task.prompt
    assert "Zweiter Versuch" not in bst.artist_task({**BRIEF, "id": 1}).prompt


def test_improve_keeps_the_better_picture(tmp_path, monkeypatch):
    import contextlib

    db = tmp_path / "b.db"
    monkeypatch.setattr(bst, "db_path", lambda: db)
    con = bst.connect()
    ids = [bst.save_brief(con, {**BRIEF, "name": n, "animal": a}, "m", 1) for n, a in (("Eins", "Motte"), ("Zwei", "Igel"))]
    for mid, pts in zip(ids, (2, 3)):
        con.execute("UPDATE monsters SET png=?, artist='m', jury_points=?, jury_recognizable=0, jury_version=? WHERE id=?",
                    (b"old", pts, bst.BESTIARY_JURY_VERSION, mid))
    con.commit()
    new_points = {ids[0]: 7, ids[1]: 1}  # first gets better, second gets worse

    class Model:
        name = "m"

    monkeypatch.setattr(bst, "serve", lambda *a, **k: contextlib.nullcontext(object()))
    monkeypatch.setattr("atelier.jury.pick_jury", lambda *a, **k: Model())
    seen_fb = []

    def fake_draw(client, m, sp, seed, feedback=None):
        seen_fb.append(feedback["points"])
        return {"score": 90, "passed": True, "grader_details": "", "grid": [], "png": b"new", "note": "",
                "timeline": None, "seconds": 1.0}

    monkeypatch.setattr(bst, "draw", fake_draw)
    monkeypatch.setattr(bst, "_verdicts", lambda cfg, prof, jury, pics, emit: iter(
        [(m, {"points": new_points[m["id"]], "recognizable": True, "seen": "x", "reason": "y"}) for m, _ in pics]))
    cfg = {"protocol": {"system_prompt": "", "seed": 42}}
    assert bst.improve(cfg, {}, Model(), None, lambda e: None) == 1
    assert sorted(seen_fb) == [2, 3]
    rows = {r["id"]: dict(r) for r in bst.connect().execute("SELECT * FROM monsters")}
    assert rows[ids[0]]["png"] == b"new" and rows[ids[0]]["jury_points"] == 7 and rows[ids[0]]["first_jury_points"] == 2
    assert rows[ids[1]]["png"] == b"old" and rows[ids[1]]["jury_points"] == 3 and rows[ids[1]]["retries"] == 1
    # already retried monsters are not picked again without explicit ids
    assert bst.improve(cfg, {}, Model(), None, lambda e: None) == 0


def test_color_fix_follows_the_look():
    b = {**BRIEF, "look": "Kleine runde Eule mit leuchtend weißen Federn.", "main_color": "B", "accent_color": "L"}
    assert bst.color_fix(b) and b["main_color"] == "W"
    b = {**BRIEF, "look": "Hellblauer Körper mit weißem Bauch.", "main_color": "B", "accent_color": "W"}
    assert bst.color_fix(b) is None and b["main_color"] == "B"  # blue family is fine
    b = {**BRIEF, "look": "Runder Körper, große Fühler.", "main_color": "Y"}
    assert bst.color_fix(b) is None  # no color named: keep
    b = {**BRIEF, "look": "Ein Brot mit Augen.", "main_color": "G", "accent_color": "G"}
    assert bst.color_fix(b) is None  # "Brot" is no "rot"


def test_checklist_points():
    assert bst.checklist_points({"tier": True, "merkmal": True, "farben": True, "sauber": True}) == 10
    assert bst.checklist_points({"tier": False, "merkmal": True, "farben": False, "sauber": True}) == 5
    assert bst.checklist_points({}) == 0


def test_animal_options_are_fixed_and_contain_the_answer():
    m = {"id": 3, "animal": "Otter"}
    a, b = bst.animal_options(m), bst.animal_options(m)
    assert a == b and len(a) == 6 and a.count("Otter") == 1
    assert bst.animal_options({"id": 9, "animal": "Drachenwurm"}).count("Drachenwurm") == 1


def test_bestiary_draws_on_48():
    from atelier.canvas import creature
    from atelier.graders import Outcome, get_grader

    task = bst.artist_task({**BRIEF, "id": 1})
    assert bst.SIZE == 48 and task.grader_args["width"] == 48 and task.grader_args["height"] == 48
    assert "32×32" not in task.prompt and "48×48" in task.prompt and "0 bis 47" in task.prompt
    assert "extra: branch" in task.prompt and "snout: pointed" in task.prompt
    grid, notes = creature.render({"body": {"shape": "oval", "color": "Y"}, "crest": {"style": "antennae"},
                                   "arms": {"style": "big_wings", "color": "O"}}, 48, 48)
    g = get_grader(task)(task, Outcome(mock_state={"grid": grid, "submitted": True}))
    assert not notes and g.score > 0 and len(grid) == 48


def test_foreign_parts_are_rejected(tmp_path):
    con = bst.connect(tmp_path / "b.db")
    raccoon = {**BRIEF, "name": "Schattig", "animal": "Waschbär", "look": "Runder Körper, kurzer Schnabel, kleine Flügel.",
               "signature": "Schattiger Flügel"}
    assert bst.foreign_parts(raccoon) == ["Schnabel", "Flügel"]
    assert "Schnabel" in bst.novelty_problem(con, raccoon)
    assert bst.foreign_parts({**raccoon, "animal": "Fledermaus", "look": "Große Flügel, Ohren."}) == []
    assert bst.foreign_parts({**raccoon, "animal": "Eule", "look": "Schnabel, Federohren."}) == []
    assert bst.foreign_parts({**raccoon, "animal": "Biene", "look": "Spitzer Schnabel, Flügel."}) == ["Schnabel"]
    assert bst.foreign_parts({**raccoon, "look": "Black mask, round ears.", "signature": "ringed tail"}) == []
