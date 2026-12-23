"""Lens (experiments/lens): remembers how things came to be. These tests need no model."""
import shutil
import sys
from pathlib import Path

import pytest

if sys.platform != "linux":  # before the imports: the sandbox needs Linux
    pytest.skip("Lens is an experiment for Linux only", allow_module_level=True)

ROOT = Path(__file__).resolve().parents[1] / "experiments/lens"
sys.path.insert(0, str(ROOT))
from engine import Engine, smallest  # noqa: E402
import fix  # noqa: E402
import page  # noqa: E402


@pytest.fixture
def kasse(tmp_path):
    shutil.copytree(ROOT / "demo/wgkasse", tmp_path / "p", ignore=shutil.ignore_patterns(".lens", "abrechnung.txt", "__pycache__"))
    return Engine(tmp_path / "p")


def edit(e, file, old, new):
    p = e.project / file
    assert p.read_text().count(old) == 1
    p.write_text(p.read_text().replace(old, new))


def test_run_remembers_where_things_come_from(kasse):
    r = kasse.run(["app.py"])
    assert r["crash"] is None and set(r["things"]) == {"output", "abrechnung.txt"}
    v = kasse.db.versions("abrechnung.txt")[-1]
    assert list(v["run"]["inputs"]) == ["ausgaben.csv"]
    assert [f["name"] for f in kasse.db.back(v["id"], "wrote")] == ["main"]
    read = kasse.db.back(kasse.db.find("input")[0]["id"], "opened")
    assert [f["name"] for f in read] == ["load"]
    amount = next(f for f in kasse.db.find("function") if f["name"] == "read_amount")
    assert amount["example"] == {"in": {"text": "'12,50'"}, "out": "1250"}


def test_check_names_the_change_that_did_it(kasse):
    kasse.run(["app.py"])
    assert {x["state"] for x in kasse.check()} == {"same"}
    edit(kasse, "share.py", '"""Who owes whom?"""', '"""Who owes whom, and how much?"""')
    edit(kasse, "money.py", "// 100},{cents", "// 100}.{cents")
    edit(kasse, "share.py", "Few payments", "As few payments")
    got = kasse.check()
    assert {x["state"] for x in got} == {"different"}
    assert all([(b["file"], b["name"]) for b in x["because"]] == [("money.py", "show_amount")] for x in got)


def test_old_input_is_used_again(kasse):
    """Making an old thing again needs its old input, also when the file has changed or is gone."""
    kasse.run(["app.py"])
    (kasse.project / "ausgaben.csv").unlink()
    assert {x["state"] for x in kasse.check()} == {"same"}


def test_two_changes_that_only_work_together():
    parts = [{"n": i} for i in range(9)]
    assert {p["n"] for p in smallest(parts, lambda some: {2, 7} <= {p["n"] for p in some})} == {2, 7}


def test_chance_and_crash_are_named(kasse):
    (kasse.project / "app.py").write_text("import random\nprint(random.random())\n")
    kasse.run(["app.py"])
    assert [x["state"] for x in kasse.check()] == ["never the same twice"]
    (kasse.project / "app.py").write_text("def half(x):\n    return x / 0\nhalf(3)\n")
    r = kasse.run(["app.py"])
    assert "ZeroDivisionError" in r["crash"] and "ZeroDivisionError" in r["things"]["output"]


def test_program_cannot_reach_home_or_network(kasse):
    if not shutil.which("bwrap"):
        pytest.skip("no sandbox here")
    (kasse.project / "app.py").write_text("import pathlib, socket\nprint(len(list(pathlib.Path.home().glob('*.*'))))\nsocket.create_connection(('1.1.1.1', 53), 2)\n")
    assert "Network is unreachable" in kasse.run(["app.py"])["crash"]


def test_repair_is_tried_out_before_it_is_offered(kasse):
    """A stand-in for the model: it suspects read_amount and proposes a useless and a right repair."""
    edit(kasse, "money.py", '(cents + "00")[:2]', '(cents + "00")[:1]')
    kasse.run(["app.py"])

    class Model:
        def choose(self, prompt, options):
            yes = "This function took part, money.py, read_amount" in prompt or "[12,50]" in prompt.partition("What the repair changed:")[2]
            return {options[0]: 0.9 if yes else 0.1, options[1]: 0.1 if yes else 0.9}

        def ask(self, prompt, n, temperature=0.0, seed=1):
            line = 'return int(euros or 0) * 100 + int((cents + "00")[:1])'
            return f"WHY: test\nOLD: {line}\nNEW: {line.replace('[:1]', '[:2]') if temperature else line.replace('100', '10')}"
    got = fix.repair(kasse, Model(), "abrechnung.txt", "Ada hat 12,50 € bezahlt, nicht 12,05 €.")
    assert got["suspects"][0]["name"] == "read_amount" and len(got["tried"]) == 2
    assert got["tried"][0]["new"].endswith("[:2])") and "12,50 €" in got["tried"][0]["now"]
    assert "[:1]" in (kasse.project / "money.py").read_text()  # nothing is changed without asking


def test_map_page_shows_what_happened(kasse):
    kasse.run(["app.py"])
    html = page.build(kasse)
    assert "read_amount" in html and "ausgaben.csv" in html and str(Path.home()) not in html


def test_mcp_server_traces_and_tries_out_without_changing_the_project(kasse):
    """A real client over standard input and output, as other programs connect."""
    import asyncio

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    edit(kasse, "money.py", '(cents + "00")[:2]', '(cents + "00")[:1]')
    kasse.run(["app.py"])
    before = (kasse.project / "money.py").read_bytes()

    async def talk():
        how = StdioServerParameters(command=sys.executable, args=[str(ROOT / "lens.py"), "--project", str(kasse.project), "mcp"])
        async with stdio_client(how) as (r, w), ClientSession(r, w) as s:
            await s.initialize()

            async def use(name, **a):
                return (await s.call_tool(name, a)).content[0].text
            return [await use("things"), await use("trace", thing="abrechnung.txt"), await use("look", thing="abrechnung.txt", function="read_amount"),
                    await use("try_change", thing="abrechnung.txt", file="money.py", old='"00")[:1]', new='"00")[:2]')]
    things, trace, look, tried = asyncio.run(talk())
    assert "abrechnung.txt" in things and "money.py, read_amount" in trace and "'12,50'" in look
    assert "became" in tried and "12,50" in tried
    assert (kasse.project / "money.py").read_bytes() == before
