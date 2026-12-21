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


def test_example_fits_the_schema():
    import jsonschema

    jsonschema.validate(blueprint.EXAMPLE, blueprint.SCHEMA)
    assert not blueprint.check(blueprint.EXAMPLE["parts"])[1]
