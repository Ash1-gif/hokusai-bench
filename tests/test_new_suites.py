import json

from atelier import animation, pixel, speed
from atelier.canvas.core import Canvas
from atelier.client import Completion
from atelier.graders import Outcome, get_grader
from atelier.mcp_bridge import run_mcp_task
from atelier.summary import headline_speed
from atelier.tasks import load_tasks
from atelier.tasks.builders import build_messages
from test_pixel import GOOD

TASKS = {t.id: t for t in load_tasks()}


def _bounce() -> list[list[str]]:
    c = Canvas()
    c.new_canvas(16, 16)
    c.draw_pixel_map(GOOD)
    c.frames_tool("add")
    c.shift(0, -1)
    c.frames_tool("add")
    c.shift(0, -1)
    c.frames_tool("add")
    c.shift(0, 1)
    return c.all_frames()


def test_shift_and_frames():
    c = Canvas()
    c.new_canvas(4, 4)
    c.draw_pixels([{"x": 1, "y": 1, "color": "K"}])
    c.shift(1, 2)
    assert c.get_pixel_map()[3][2] == "K" and c.get_pixel_map()[1][1] == "."
    c.frames_tool("add")
    c.frames_tool("add")
    assert c.frames_tool("delete")["frames"] == 2


def test_animation_grade_ranks_loops():
    pal = pixel.WATER_PALETTE
    good = animation.grade(_bounce(), 16, 16, pal, frames_wanted=4, symmetric=True)
    frozen = animation.grade([GOOD] * 4, 16, 16, pal, frames_wanted=4, symmetric=True)
    single = animation.grade([GOOD], 16, 16, pal, frames_wanted=4, symmetric=True)
    assert good["score"] >= 85, good
    assert frozen["score"] < good["score"] - 20
    assert single["score"] < frozen["score"]
    assert animation.grade(None, 16, 16, pal)["score"] == 0


def test_animation_over_mcp(tmp_path):
    task = TASKS["anim.slime_bounce"]
    calls = [("draw_pixel_map", {"grid": GOOD}), ("frames", {"action": "add"}), ("shift", {"dy": -1}),
             ("frames", {"action": "add"}), ("shift", {"dy": -1}), ("frames", {"action": "add"}),
             ("shift", {"dy": 1}), ("check_animation", {"frames": 4}), ("submit_work", {})]

    class Client:
        turn = 0

        def chat(self, msgs, tools=None, **kw):
            if self.turn >= len(calls):
                return Completion(content="fertig")
            name, args = calls[self.turn]
            self.turn += 1
            return Completion(tool_calls=[{"id": str(self.turn), "type": "function",
                                           "function": {"name": name, "arguments": json.dumps(args)}}])

    loop, trace, grid = run_mcp_task(Client(), [{"role": "user", "content": "x"}], task.tools, tmp_path, "t",
                                     max_steps=12, max_tokens=100, temperature=0.6, seed=1, reasoning="off",
                                     deadline=1e18)
    assert all(t["args_ok"] for t in trace), trace
    frames = json.loads((tmp_path / "frames.json").read_text(encoding="utf-8"))
    assert len(frames) == 4
    g = get_grader(task)(task, Outcome(mock_state={"frames": frames, "submitted": True, "grid": grid}))
    assert g.passed and g.artifacts["gif"][:3] == b"GIF" and g.artifacts["png"][:4] == b"\x89PNG"


def test_instructions_grader():
    task = TASKS["follow.packing_list"]
    good = "<<Bergtour>>\n- Feste Schuhe\n- Regenjacke\n- Brot und Käse\n- Sonnencreme\n- Karte\nGute Reise!"
    bad = "Hier ist deine Liste:\n- Wasserflasche\n- Schuhe"
    g = get_grader(task)(task, Outcome(content=good))
    assert g.passed and g.score == 100, g.details
    g = get_grader(task)(task, Outcome(content=bad))
    assert not g.passed and g.score < 40, g.details

    task = TASKS["follow.lighthouse"]
    text = ("am rand der klippe steht ein alter turm aus grauem stein. sein licht wandert langsam über das "
            "schwarze wasser. wenn der nebel vom meer heraufzieht hört man nur das horn. die schiffer kennen "
            "den weg auch im nebel weil der turm seit hundert jahren jede nacht für sie wacht.")
    g = get_grader(task)(task, Outcome(content=text))
    assert g.passed, g.details


def test_alchemy_and_needles():
    task = TASKS["logic.alchemy"]
    assert get_grader(task)(task, Outcome(content="... \nANTWORT: 20, 5, 0")).passed
    task = TASKS["longctx.multi_needle_16k"]
    doc = build_messages(task, "sys")[1]["content"]
    for fact in task.builder_args["facts"]:
        assert fact in doc
    assert doc.index("214") < doc.index("KOMPASS") < doc.index("Margarethe")
    g = get_grader(task)(task, Outcome(content="1. 214\n2. KOMPASS-58\n3. Margarethe"))
    assert g.passed
    g = get_grader(task)(task, Outcome(content="1. 214\n2. weiß nicht\n3. Margarethe"))
    assert not g.passed and 60 < g.score < 70


def test_offload_levels_and_summary():
    assert speed.offload_levels(32, [0.0, 0.25, 0.5, 0.75, 1.0]) == [0, 8, 16, 24, 999]
    assert speed.offload_levels(None, [0.0, 0.5, 1.0]) == [999]
    base = {"model": "m", "suite": "A", "device": "d", "hardware": {}}
    rows = [
        dict(base, task_id="speed.llama_bench", case="tg128@d0", status="ok", decode_tps=20.0,
             measured_by="llama-bench"),
        dict(base, task_id="speed.offload", case="tg@ngl0", status="ok", decode_tps=4.0, measured_by="llama-bench",
             ngl=0),
        dict(base, task_id="speed.offload", case="tg@nglalle", status="error", measured_by="llama-bench", ngl=999),
        dict(base, task_id="speed.context", case="ctx16k", status="ok", ttft_s=3.2, prefill_tps=5000.0),
    ]
    from atelier.summary import device_label
    h = headline_speed(rows, device_label(rows[0]), "m")
    assert h["decode_tps"] == 20.0 and h["decode_tps_8k"] is None  # offload rows stay out of the headline
    assert h["offload"]["0"]["tg"] == 4.0 and h["offload"]["alle"]["tg"] is None
    assert h["context_curve"]["ctx16k"]["ttft_s"] == 3.2


def _bench_cmd(monkeypatch, tmp_path, **kw):
    """Run speed.llama_bench with a fake subprocess and return the command it would start."""
    import subprocess
    seen = {}

    def fake_run(cmd, **_):
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout=b"[]")
    monkeypatch.setattr(subprocess, "run", fake_run)
    model = {"path": str(tmp_path / "m.gguf"), "size_bytes": 1}
    cfg = {"server": {"ngl": 999, "flash_attn": "on"}}
    speed.llama_bench("llama-bench", model, cfg, [], 512, 128, [0], 1, tmp_path / "l.log", **kw)
    return seen["cmd"]


def test_offload_curve_measures_pp_without_op_offload(monkeypatch, tmp_path):
    # #11: at -ngl 0 llama.cpp still moves big prompt batches to the GPU unless -nopo 1 is set.
    cmd = _bench_cmd(monkeypatch, tmp_path, ngl=0, op_offload=False)
    i = cmd.index("-nopo")
    assert cmd[i + 1] == "1" and cmd[cmd.index("-ngl") + 1] == "0"
    assert "-nopo" not in _bench_cmd(monkeypatch, tmp_path, ngl=0)  # normal speed runs keep the default
    task = next(t for t in load_tasks() if t.id == "speed.offload")
    assert task.version >= 2 and task.builder_args["op_offload"] is False


def test_report_labels_offload_cpu_point(tmp_path):
    from test_report_i18n import _fake_run

    from atelier.report import i18n, write_report
    _fake_run(tmp_path)
    base = {"model": "m1", "provider": "llama.cpp", "quant": "Q4", "reasoning": "off", "attempt": 1,
            "task_version": 2, "task_hash": "h", "kind": "speed", "suite": "A", "task_id": "speed.offload",
            "task_title": "Teil-Offload", "status": "ok", "measured_by": "llama-bench"}
    rows = [dict(base, case="tg@ngl0", decode_tps=9.5, ngl=0, attempt_key="o1"),
            dict(base, case="pp@ngl0", prefill_tps=88.0, ngl=0, attempt_key="o2"),
            dict(base, case="tg@nglalle", decode_tps=40.0, ngl=999, attempt_key="o3"),
            dict(base, case="pp@nglalle", prefill_tps=2574.0, ngl=999, attempt_key="o4")]
    with open(tmp_path / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))
    i18n.MISSING.clear()
    write_report([tmp_path], {}, tmp_path / "report.html")
    de = (tmp_path / "report.html").read_text(encoding="utf-8")
    en = (tmp_path / "report.en.html").read_text(encoding="utf-8")
    assert "0 (nur CPU): 9,5 / 88 t/s" in de or "0 (nur CPU): 9.5 / 88 t/s" in de
    assert "CPU only" in en and "without op offload" in en
    assert not i18n.MISSING, sorted(i18n.MISSING)


def test_animation_too_few_frames_fails():
    two = _bounce()[:2]
    res = animation.grade(two, 16, 16, pixel.WATER_PALETTE, frames_wanted=4, symmetric=True)
    assert res["score"] < 70, res


def test_quant_grouping_and_parse():
    from atelier import quant
    a = {"architecture": "qwen3", "params": 100, "base_name": "Qwen3-4B", "quant": "Q4_K_M", "name": "x"}
    b = {"architecture": "qwen3", "params": 100, "base_name": "Qwen3-4B", "quant": "Q8_0", "name": "y"}
    c = {"architecture": "qwen3", "params": 100, "base_name": "Qwen3-4B-Instruct", "quant": "Q8_0", "name": "z"}
    g = quant.groups([a, b, c])
    assert len(g) == 2 and [m["quant"] for m in g[quant.group_key(a)]] == ["Q8_0", "Q4_K_M"]
    out = ("Mean PPL(Q)                   :  17.802743 ±   1.097451\n"
           "Mean    KLD:   0.051234 ±   0.000900\n99.0%   KLD:   0.400000\nSame top p:  93.100 ±  0.400 %\n")
    res = quant.parse(out)
    assert res["kld"] == 0.051234 and res["same_top"] == 93.1 and res["ppl"] == 17.802743
    assert quant.text_path().stat().st_size > 50_000


def test_select_standard_mode():
    from atelier.config import load_config
    from atelier.tasks import load_tasks, select
    tasks = load_tasks(load_config())
    full, mode_full = select(tasks, "full")
    std, mode = select(tasks, "standard")
    assert mode == "standard" and mode_full == "full"
    assert [t.id for t in std] == [t.id for t in full]
    part, mode = select(tasks, "standard:E,F")
    assert mode == "standard" and part and {t.suite for t in part} == {"E", "F"}
