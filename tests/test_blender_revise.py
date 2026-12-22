"""Changing a finished object by one sentence: only what is named may change."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "blender"))

import revise  # noqa: E402

NONE = {"change": [], "remove": [], "add": []}
ROCKET = [
    {"name": "rumpf", "shape": "cylinder", "diameter": 0.4, "length": 1.0, "color": "#ffffff", "on": "ground", "side": "top"},
    {"name": "nase", "shape": "cone", "diameter": 0.4, "length": 0.5, "color": "#ff0000", "on": "rumpf", "side": "top"},
    {"name": "antenne", "shape": "cone", "diameter": 0.03, "length": 0.1, "color": "#333333", "on": "nase", "side": "top"}]


def test_nothing_named_nothing_changes():
    assert revise.revise(ROCKET, NONE) == ROCKET


def test_round_tip_keeps_its_size_and_the_rest():
    out = revise.revise(ROCKET, {**NONE, "change": [{"name": "nase", "shape": "dome"}]})
    assert out[1] == {**ROCKET[1], "shape": "dome"}
    assert [out[0], out[2]] == [ROCKET[0], ROCKET[2]]
    box = revise.revise(ROCKET, {**NONE, "change": [{"name": "nase", "shape": "box"}]})[1]
    assert (box["width"], box["depth"], box["height"]) == (0.4, 0.4, 0.5) and "diameter" not in box


def test_what_sits_on_a_removed_part_goes_with_it():
    wing = {**ROCKET[1], "name": "flosse", "on": "rumpf", "side": "left"}
    rocket = [*ROCKET, wing]
    out = revise.revise(rocket, {**NONE, "remove": ["nase"]})
    assert [p["name"] for p in out] == ["rumpf", "flosse"]
    out = revise.revise(rocket, {**NONE, "remove": ["rumpf"]})  # carries more than half: only the part itself goes
    assert [(p["name"], p["on"]) for p in out] == [("nase", "ground"), ("antenne", "nase"), ("flosse", "ground")]
    ball = {"name": "nase", "shape": "sphere", "diameter": 0.4, "color": "#ff0000", "on": "rumpf", "side": "top"}
    out = revise.revise(rocket, {**NONE, "remove": ["nase"], "add": [ball]})  # removed and added again: replaced
    assert out[1] == ball and len(out) == 4
    assert len(revise.revise(ROCKET, {**NONE, "remove": ["rumpf", "nase", "antenne"]})) == 3


def test_bigger_longer_and_the_whole_object():
    out = revise.revise(ROCKET, {**NONE, "change": [{"name": "nase", "longer": 2}, {"name": "antenne", "bigger": 2, "move": [0, 0, 0], "tilt": 0}]})
    assert (out[1]["diameter"], out[1]["length"]) == (0.4, 1.0) and (out[2]["diameter"], out[2]["length"]) == (0.06, 0.2)
    assert set(out[2]) == set(ROCKET[2])  # fields that say nothing new leave no trace
    assert [p["length"] for p in revise.revise(ROCKET, {"stretch": [1, 1, 2]})] == [2.0, 1.0, 0.2]


def test_longer_follows_the_longest_side_of_a_lying_box():
    blade = {"name": "blatt", "shape": "box", "width": 5.0, "depth": 0.4, "height": 0.1, "color": "#111111", "on": "ground", "side": "top"}

    def changed(**fields):
        out = revise.revise([blade], {**NONE, "change": [{"name": "blatt", **fields}]})[0]
        return out["width"], out["depth"], out["height"]
    assert changed(longer=0.5) == (2.5, 0.4, 0.1)
    assert changed(taller=2) == (5.0, 0.4, 0.2)
    assert changed(thicker=2) == (5.0, 0.8, 0.2)
    assert changed(bigger=2) == (10.0, 0.8, 0.2)


def test_every_case_fits_the_library():
    import json
    library = json.loads(revise.LIBRARY_FILE.read_text(encoding="utf-8"))
    for key, _, allowed, check in revise.CASES + revise.NEW_CASES + revise.FRESH_CASES:
        assert (allowed or set()) <= {p["name"] for p in library[key]}, key
        assert not revise.judge(library[key], library[key], allowed, check)[0], f"{key}: already fulfilled before the change"
