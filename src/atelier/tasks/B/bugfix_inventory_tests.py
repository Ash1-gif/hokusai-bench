"""Hidden tests for code.bugfix_inventory. Prints one line: RESULT {"passed": n, "total": m, "failures": [...]}"""
import copy
import json
import os
import sys

results = []


def case(fn):
    try:
        fn()
        results.append((fn.__name__, None))
    except BaseException as exc:  # noqa: BLE001
        results.append((fn.__name__, f"{type(exc).__name__}: {exc}"[:120]))
    return fn


try:
    from solution import merge_inventories
except BaseException as exc:  # noqa: BLE001
    print("RESULT " + json.dumps({"passed": 0, "total": 8,
                                  "failures": [f"Import: {type(exc).__name__}: {exc}"[:150]]}))
    sys.stdout.flush()
    os._exit(0)


@case
def simple_merge():
    out = merge_inventories([[{"item": "Apfel", "count": 3}], [{"item": "apfel", "count": 4}]])
    assert out == [{"item": "apfel", "count": 7}], out


@case
def strips_spaces():
    out = merge_inventories([[{"item": " Seil ", "count": 2}, {"item": "seil", "count": 1}]])
    assert out == [{"item": "seil", "count": 3}], out


@case
def ignores_zero():
    out = merge_inventories([[{"item": "stein", "count": 0}, {"item": "holz", "count": 2}]])
    assert out == [{"item": "holz", "count": 2}], out


@case
def ignores_negative():
    out = merge_inventories([[{"item": "holz", "count": -5}, {"item": "holz", "count": 2}]])
    assert out == [{"item": "holz", "count": 2}], out


@case
def exact_stack():
    out = merge_inventories([[{"item": "pfeil", "count": 10}]], max_stack=10)
    assert out == [{"item": "pfeil", "count": 10}], out


@case
def splits_stacks():
    out = merge_inventories([[{"item": "pfeil", "count": 25}]], max_stack=10)
    assert out == [{"item": "pfeil", "count": 10}, {"item": "pfeil", "count": 10},
                   {"item": "pfeil", "count": 5}], out


@case
def sorted_names():
    out = merge_inventories([[{"item": "Zange", "count": 1}, {"item": "axt", "count": 1}, {"item": "Brot", "count": 1}]])
    assert [e["item"] for e in out] == ["axt", "brot", "zange"], out


@case
def input_unchanged():
    inv = [[{"item": " Apfel ", "count": 3}], [{"item": "apfel", "count": 0}]]
    before = copy.deepcopy(inv)
    merge_inventories(inv)
    assert inv == before, "Eingabe wurde verändert"


failures = [f"{name}: {err}" for name, err in results if err]
print("RESULT " + json.dumps({"passed": sum(1 for _, e in results if e is None),
                              "total": len(results), "failures": failures}))
sys.stdout.flush()
os._exit(0)
