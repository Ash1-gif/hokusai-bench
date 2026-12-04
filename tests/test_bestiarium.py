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
