"""Euler core without model and Blender: starting points, titles, protocol, undo, files."""

import json

import pytest

from atelier.euler import edit, parts as P, studio
from atelier.euler.start import find, templates


@pytest.mark.parametrize("order, want", [
    ("Build a small red cat", "cat"), ("Baue eine Katze, die auf einem Sofa sitzt.", "cat"), ("build a fishing boat with a flag", "ship"),
    ("Bau mir ein Straßenschild", "streetsign"), ("Make me a castle please", "castle"), ("a double bed", "bed"), ("Build a red racing car", "racing_car"), ("Baue ein rotes Auto", "car"),
    ("build a cat house", None), ("Baue einen Ritterschild", "shield"), ("Baue einen Drachen", None), ("Baue eine Achterbahn", None), ("build a scarf", None),
    ("Build an umbrella", "umbrella"), ("build a shopping cart", None), ("build a pancake", None), ("", None)])
def test_find(order, want):
    assert find(order) == want


def test_templates_are_buildable_lists():
    for name, t in templates().items():
        order, problems = P.check([{**P.DEFAULTS, **p} for p in t["parts"]])
        assert len(order) == len(t["parts"]) and not problems, name


def test_examples_and_free_shapes():
    for name, ex in P.EXAMPLES:
        assert not P.check([{**P.DEFAULTS, **p} for p in ex["parts"]])[1], name
    pot, spout, *_ = P.EXAMPLES[0][1]["parts"]
    assert P.extents(pot) == (0.36, 0.36, 0.25)
    from atelier.euler import edit
    wide = edit.stretch([pot, spout], [2, 2, 1])
    assert P.extents(wide[0])[:2] == (0.72, 0.72) and wide[1]["path"][-1] == [0.28, 0, 0.13]


def test_detail_only_adds():
    from atelier.euler import edit
    small = {"name": "body", "shape": "sphere", "diameter": 5, "color": "#ffffff", "on": "body", "side": "front"}
    lost = {**small, "name": "lost", "on": "nowhere"}
    out = edit.detail([BOX], "body", [small, lost, {**small, "name": "dot", "diameter": 0.1}])
    assert out[0] == BOX and [p["name"] for p in out] == ["body", "body_2", "dot"] and out[1]["diameter"] == 0.8


def test_detail_stays_on_the_part():
    from atelier.euler import edit
    kinds = edit.detail_schema("body")["properties"]["add"]["items"]["anyOf"]
    assert all(k["properties"]["on"] == {"type": "string", "enum": ["body"]} for k in kinds)
    assert P.SCHEMA["properties"]["parts"]["items"]["anyOf"][0]["properties"]["on"] != {"type": "string", "enum": ["body"]}


@pytest.mark.parametrize("free, fits, tight", [(6000, False, False), (7000, True, True), (9000, True, False)])
def test_memory_of_a_small_laptop(free, fits, tight, monkeypatch, tmp_path):
    from atelier import memstore
    from atelier.config import load_config
    from atelier.detect import system
    monkeypatch.setattr(system, "mem_available_mb", lambda: free)
    monkeypatch.setattr(memstore, "measured_mb", lambda *a: None)
    s = studio.Studio(load_config())
    s._models = [{"name": "qwen3.5-9b", "chat_template": True, "path": str(tmp_path / "m.gguf"), "file_size": 5680522464}]
    m = s.usable()[0]
    assert (m["fits"], m["tight"]) == (fits, tight)


def test_wheels_in_the_same_place_are_a_problem():
    wheel = {"name": "front", "shape": "cylinder", "diameter": 0.25, "length": 0.1, "color": "#111111", "on": "body", "side": "right", "points": "right"}
    pair = [BOX, wheel, {**wheel, "name": "rear", "diameter": 0.22}]
    assert P.check([{**P.DEFAULTS, **p} for p in pair])[1]
    pair[2]["shift"] = [0, 0.3, 0]
    assert not P.check([{**P.DEFAULTS, **p} for p in pair])[1]


def test_title():
    assert studio.title_of("Build me a red cat.") == "Red cat"
    assert studio.title_of("Baue eine Burg") == "Burg"


class FakeBlender:
    def alive(self):
        return True

    def stop(self):
        pass


@pytest.fixture
def st(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(studio, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(studio.platformdirs, "user_downloads_dir", lambda: str(tmp_path / "Downloads"))
    s = studio.Studio({"paths": {}})
    s.blender = FakeBlender()
    monkeypatch.setattr(s, "load", lambda name: None)

    def build(parts, glb):
        glb.parent.mkdir(parents=True, exist_ok=True)
        glb.write_bytes(b"glTF" + str(len(parts)).encode())
        return [], [{"name": p["name"], "vert": [], "tri": [0, 1, 2], "color": p["color"]} for p in parts]
    monkeypatch.setattr(s, "build", build)
    return s


BOX = {"name": "body", "shape": "box", "width": 1, "depth": 1, "height": 1, "color": "#112233", "on": "ground", "side": "top"}


def test_make_change_undo_save_open(st, monkeypatch, capsys):
    answers = iter([{"answer": "no"}, {"parts": [BOX]}, {"change": [{"name": "body", "color": "#ff0000"}], "remove": [], "add": []}])
    monkeypatch.setattr(st, "ask", lambda *a: (lambda j: {"json": j, "text": json.dumps(j)})(next(answers)))
    st.run({"op": "make", "text": "Build a gadget", "model": "m"})
    st.run({"op": "change", "text": "make it red", "model": "m"})
    assert [v["parts"][0]["color"] for v in st.object["versions"]] == ["#112233", "#ff0000"]
    st.run({"op": "save"}), st.run({"op": "save"})
    st.run({"op": "paint", "part": "body", "color": "#00ff00"}), st.run({"op": "level", "level": 4})
    assert st.object["versions"][-1]["parts"][0]["color"] == "#00ff00" and st.object["versions"][-1]["level"] == 4
    st.run({"op": "undo"})
    st.run({"op": "undo"})
    assert st.object["versions"][-1]["parts"][0]["color"] == "#112233"
    assert sorted(f.name for f in st.root.parent.glob("Downloads/*")) == ["gadget-2.glb", "gadget.glb"]
    id = st.object["id"]
    st.object = None
    st.run({"op": "open", "id": id})
    assert st.object["title"] == "Gadget" and st.saved()[0]["versions"] == 1
    events = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert [e["version"] for e in events if e["event"] == "object"] == [1, 2, 3, 3, 2, 1, 1]
    assert [e["file"] for e in events if e["event"] == "saved"] == ["gadget.glb", "gadget-2.glb"]


def test_animal(st, monkeypatch, capsys):
    from atelier.euler import figure, fourlegs
    answers = iter([{"answer": "yes"}, {**fourlegs.KNOWN["cat"], "young": False, "cuteness": 1}, {"tail_length": 9, "color": "red"}])
    monkeypatch.setattr(st, "ask", lambda *a: (lambda j: {"json": j, "text": ""})(next(answers)))
    monkeypatch.setattr(st, "build", lambda f, glb: (glb.parent.mkdir(parents=True, exist_ok=True), figure.make(f), ([], [{"name": "body", "vert": [], "tri": []}]))[-1])
    st.run({"op": "make", "text": "Build a cat", "model": "m"})
    st.run({"op": "change", "text": "longer tail", "model": "m"})
    assert st.object["versions"][-1]["fields"]["tail_length"] == 1.3 and st.object["versions"][-1]["fields"]["color"] == "#e8923a"
    st.run({"op": "set", "field": "ear_shape", "value": "round"}), st.run({"op": "set", "field": "ear_shape", "value": "cube"})
    st.run({"op": "paint", "part": "body", "color": "#000000"})
    assert len(st.object["versions"]) == 3 and st.object["versions"][-1]["fields"]["ear_shape"] == "round"


def test_refuses(st):
    for cmd in ({"op": "undo"}, {"op": "save"}, {"op": "change", "text": "x", "model": "m"}, {"op": "open", "id": "../secret"}):
        with pytest.raises(studio.Refused):
            st.run(cmd)


def test_complaint_about_the_whole_object_builds_again(st, monkeypatch):
    monkeypatch.setattr(st, "usable", lambda: [{"name": "small", "rank": 3}, {"name": "large", "rank": 0}])
    asked = []
    keep = {"stretch": [1, 1, 1], "remove": [], "recolor": [], "add": []}

    def ask(msgs, schema, *a):
        asked.append(msgs[0]["content"])
        j = {"answer": "no"} if "answer" in schema.get("properties", {}) else {"rebuild": True} if "anyOf" in schema else keep if "stretch" in schema["properties"] else {"parts": [BOX]}
        return {"json": j, "text": json.dumps(j)}
    monkeypatch.setattr(st, "ask", ask)
    st.run({"op": "make", "text": "Build a red car", "model": "small"})
    st.run({"op": "change", "text": "this does not look like a car", "model": "small"})
    assert [v["start"] for v in st.object["versions"]] == ["car", "car"]  # a small model stays with the template
    st.run({"op": "change", "text": "this does not look like a car", "model": "large"})
    assert st.object["versions"][-1]["start"] is None and "does not look like a car" in asked[-1]
    st.run({"op": "undo"})
    assert len(st.object["versions"]) == 2


def test_a_wish_for_something_new_touches_nothing_else():
    hat = {**BOX, "name": "hat", "on": "body"}
    assert edit.revise([BOX], {"add": [hat]}) == [BOX, hat]
    assert edit.revise([BOX, hat], {"remove": ["hat"]}) == [BOX]
    forms = [f["required"] for f in edit.change_schema([BOX])["anyOf"]]
    assert ["add"] in forms and ["remove"] in forms and ["rebuild"] in forms


def test_loose_parts_are_set_in_contact():
    from atelier.config import load_config
    from atelier.euler import parts as P
    from atelier.euler.blender import Blender, find_blender
    binary = find_blender(load_config())
    if not binary:
        pytest.skip("no Blender")
    ring = {"name": "ring", "shape": "torus", "diameter": 4, "thickness": 0.1, "color": "#ffffff", "on": "body", "side": "middle"}
    leg = {"name": "leg", "shape": "box", "width": 0.1, "depth": 0.1, "height": 0.1, "color": "#ffffff", "on": "ball", "side": "right", "around": 3}
    ball = {"name": "ball", "shape": "sphere", "diameter": 0.4, "color": "#ffffff", "on": "body", "side": "front", "shift": [0.5, 0, 0]}
    b = Blender(binary).start()
    try:
        moved = []
        P.build(b, [BOX, ring], 1, moved)
        assert moved == []  # a ring around something may float
        legs = {"name": "leg", "shape": "box", "width": 0.05, "depth": 0.05, "height": 0.7, "color": "#ffffff", "on": "ground", "side": "top", "shift": [0.4, 0, 0], "mirror": True}
        top = {"name": "top", "shape": "box", "width": 1, "depth": 0.6, "height": 0.05, "color": "#ffffff", "on": "ground", "side": "top", "shift": [0, 0, 0.7]}
        for height, gaps in ((0.7, 0), (0.9, 1)):  # a table top planned as a height above the ground rests on its legs
            P.build(b, [legs, {**top, "shift": [0, 0, height]}], 1, moved := [])
            low = next(o for o in b.call({"op": "scene"})["objects"] if o["name"] == "top")["bbox_min"][2]
            assert abs(low - 0.7) < 0.01 and len(moved) == gaps
        # A backrest higher than the thin rim of its seat stays at the rim, as high as planned.
        seat = {"name": "seat", "shape": "box", "width": 0.44, "depth": 0.44, "height": 0.04, "color": "#ffffff", "on": "ground", "side": "top", "shift": [0, 0, 0.4]}
        rest = {"name": "rest", "shape": "box", "width": 0.44, "depth": 0.03, "height": 0.4, "color": "#ffffff", "on": "seat", "side": "front", "shift": [0, 0, 0.19]}
        foot = {"name": "foot", "shape": "box", "width": 0.04, "depth": 0.04, "height": 0.4, "color": "#ffffff", "on": "seat", "side": "bottom", "shift": [0.18, 0.18, 0], "around": 4}
        P.build(b, [seat, rest, foot], 1)
        got = {o["name"]: o for o in b.call({"op": "scene"})["objects"]}
        assert got["rest"]["bbox_max"][1] < got["seat"]["bbox_min"][1] + 0.05
        assert abs(got["rest"]["center"][2] - got["seat"]["center"][2] - 0.19) < 0.005
        # Four equal groups planned without a distance stand apart, and clear of what is in the middle.
        desk = {"name": "desk", "shape": "box", "width": 1.2, "depth": 1, "height": 0.7, "color": "#ffffff", "on": "ground", "side": "top"}
        assert P.build(b, [desk, {**seat, "around": 4}, rest, foot], 1) == []
        objs = b.call({"op": "scene"})["objects"]
        seats = [o for o in objs if o["name"].startswith("seat")]
        assert len(seats) == 4 and len({tuple(round(v, 1) for v in o["center"][:2]) for o in seats}) == 4
        assert all(max(abs(v) for v in o["center"][:2]) > 0.8 for o in seats)
        P.build(b, [BOX, ball, leg], 1, moved := [])
        first = moved
        P.build(b, [BOX, {**ball, "mirror": True, "shape": "sphere"}], 1, moved := [])
        assert all(gap < 0.5 for _, gap in first + moved)
    finally:
        b.stop()


def test_unload_keeps_the_object(st):
    stopped = []
    st.object, st.model = {"id": "x"}, "m"
    st.server = type("S", (), {"stop": lambda self: stopped.append(1)})()
    st.run({"op": "unload"})
    assert stopped == [1] and st.model is None and st.object


def test_tide_tells_the_real_memory(monkeypatch, capsys):
    from atelier.detect import system
    free = iter([9000, 4000])
    monkeypatch.setattr(system, "mem_available_mb", lambda: next(free))
    monkeypatch.setattr(system, "mem_total_mb", lambda: 16000)
    with studio.tide():
        pass
    events = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert [(e["free_mb"], e["last"]) for e in events] == [(9000, False), (4000, True)] and events[0]["total_mb"] == 16000
