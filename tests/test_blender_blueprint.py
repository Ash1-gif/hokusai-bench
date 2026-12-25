"""Parts list of the light mode: order and problems, without Blender or a model."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments/blender"))
blueprint = pytest.importorskip("blueprint")


def part(name, on="ground"):
    return {"name": name, "on": on}


def test_targets_are_built_first():
    order, problems = blueprint.check([part("kopf", "bauch"), part("bauch", "fuss"), part("fuss")])
    assert [p["name"] for p in order] == ["fuss", "bauch", "kopf"] and not problems


def test_unknown_target_loop_and_double_name_are_named():
    order, problems = blueprint.check([part("a"), part("a"), part("b", "x"), part("c", "d"), part("d", "c")])
    assert [p["name"] for p in order] == ["a"]
    assert len(problems) == 3 and "mehrfach" in problems[0] and "'x'" in problems[1] and "c, d" in problems[2]


def test_parts_in_the_same_place_are_reported():
    legs = [{**part(n, "platte"), "side": "bottom", "shift": [x, 0, 0]} for n, x in (("a", 0.3), ("b", -0.3), ("c", 0.3), ("d", 0.3))]
    order, problems = blueprint.check([part("platte"), *legs])
    assert len(order) == 5 and len(problems) == 1 and "a, c, d" in problems[0]


def test_example_fits_the_schema():
    import jsonschema

    jsonschema.validate(blueprint.EXAMPLE, blueprint.SCHEMA)
    assert not blueprint.check(blueprint.EXAMPLE["parts"])[1]


def test_each_shape_has_its_own_sizes():
    assert blueprint.extents({"shape": "sphere", "diameter": 0.4}) == (0.4, 0.4, 0.4)
    assert blueprint.extents({"shape": "cone", "diameter": 0.1, "length": 0.3}) == (0.1, 0.1, 0.3)
    assert blueprint.extents({"shape": "box", "width": 1, "depth": 0.5, "height": 99}) == (1.0, 0.5, 20.0)


def test_tilt_takes_attached_parts_along():
    parts = [part("fuss"), part("arm", "fuss"), part("schirm", "arm"), part("knopf", "schirm"), part("kabel", "fuss")]
    assert blueprint.family("arm", parts) == ["arm", "schirm", "knopf"]


def test_blind_check_compares_words():
    import blind

    assert blind.rank("tree", ["Lutscher", "Laubbaum", "Pilz"]) == 2
    assert blind.rank("car", ["Schrank", "Koffer", "Box"]) is None
    assert set(blind.WORDS) >= {*blueprint.SENTENCES, "snowman", "chest"}


def test_examples_can_be_built_as_written():
    for ex in [blueprint.EXAMPLE, *(e for _, _, e in blueprint.MORE_EXAMPLES)]:
        order, problems = blueprint.check(ex["parts"])
        assert not problems and len(order) == len(ex["parts"])


def test_library_holds_no_development_or_test_object():
    import blind
    import run

    assert not set(blueprint.LIBRARY) & {*blueprint.SENTENCES, *run.TASKS}
    assert set(blind.WORDS) >= {*blueprint.LIBRARY, *blueprint.HITS}
    assert not set(blueprint.HITS) & {*blueprint.SENTENCES, *run.TASKS, *blueprint.LIBRARY}


def test_every_template_has_one_category_and_orders_stay_apart():
    import pick
    import run

    listed = [n for names in pick.CATEGORIES.values() for n in names]
    assert sorted(listed) == sorted(blueprint.LIBRARY)
    orders = " ".join(pick.ORDERS).lower()
    assert not set(pick.ORDERS) & {*blueprint.SENTENCES.values(), *run.TASKS.values()}
    for word in ("schneemann", "truhe", "lampe", "baum", "brunnen", "tasse", "tisch", "leuchtturm", "schubkarre"):
        assert word not in orders


def test_edit_keeps_the_template_standing():
    base = [{**part("mast"), "side": "top"}, {**part("schild", "mast"), "side": "top"}, {**part("pfeil", "schild"), "side": "top"}]
    base = [{**p, "shape": "box", "width": 1, "depth": 1, "height": 1, "color": "#0000ff"} for p in base]
    none = {"stretch": [1, 1, 1], "remove": [], "recolor": [], "add": []}
    assert blueprint.apply_edit(base, none) == base
    red = blueprint.apply_edit(base, {**none, "recolor": [{"name": "schild", "color": "#ff0000"}], "stretch": [1, 1, 9]})
    assert [p["color"] for p in red] == ["#0000ff", "#ff0000", "#0000ff"]
    assert red[1]["height"] == 2  # stretch is capped
    cut = blueprint.apply_edit(base, {**none, "remove": ["mast", "schild", "pfeil"]})
    assert [p["name"] for p in cut] == ["mast", "schild"]  # parts that carry others stay
    big = {**base[0], "name": "neu", "on": "mast", "width": 50}
    lost = {**big, "name": "lose", "on": "gibt es nicht"}
    added = blueprint.apply_edit(base, {**none, "add": [big, lost]})
    assert added[-1]["name"] == "neu" and added[-1]["width"] == 0.5 and len(added) == 4
