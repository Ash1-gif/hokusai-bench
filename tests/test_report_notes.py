"""The report says what the reader has to know. One part per open issue."""

import json

import pytest

from atelier.report import i18n, write_report


def report(d, rows=(), artist=None, protocol=None, verdicts=(), power="balanced", cfg=None):
    """A small run on disk, as a report: (German, English)."""
    base = {"model": "m1", "provider": "llama.cpp", "quant": "Q4_K_M", "reasoning": "off", "attempt": "1/1", "suite": "B",
            "task_id": "logic.type_damage", "task_title": "Logik: Typ-Schaden", "task_version": 1, "task_hash": "h",
            "kind": "chat", "status": "ok", "score": 80.0, "passed": True, "total_s": 3.0, "grader_details": "ok"}
    (d / "profile.json").write_text(json.dumps({
        "hardware": {"device_model": "Testgerät", "cpu": "x", "ram_gb": 32}, "device_profile_hash": "abcdef12",
        "power": {"on_ac_power": True, "power_profile": power}, "llama_cpp": {"devices": [{}]}}), encoding="utf-8")
    (d / "plan.json").write_text(json.dumps({"suite": "quick", "reasoning": "off", "finished": True,
                                             "protocol": protocol or {"task_timeout_s": 300}}), encoding="utf-8")
    (d / "artists.json").write_text(json.dumps({"m1": artist or {}}), encoding="utf-8")
    all_rows = [{**base, "attempt_key": f"k{i}", **r} for i, r in enumerate(rows or [{}])]
    (d / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in all_rows), encoding="utf-8")
    if verdicts:
        from atelier.jury import JURY_FILE, JURY_VERSION
        (d / JURY_FILE).write_text("".join(json.dumps(
            {"status": "ok", "punkte": 3, "erkennbar": True, "beschreibung": "", "begruendung": "", "model": "m1",
             "jury_version": JURY_VERSION, **v}) + "\n" for v in verdicts), encoding="utf-8")
    i18n.MISSING.clear()
    write_report([d], cfg or {}, d / "report.html")
    assert not i18n.MISSING, sorted(i18n.MISSING)
    return (d / "report.html").read_text(encoding="utf-8"), (d / "report.en.html").read_text(encoding="utf-8")


def test_8_one_pass_is_said(tmp_path):
    de, en = report(tmp_path)
    assert "Nur ein Durchgang pro Auftrag. Abstände unter 5 Punkten sind nicht belastbar." in de
    assert "Only one pass per task." in en


def test_8_several_passes_need_no_note(tmp_path):
    de, _ = report(tmp_path, [{"attempt": "1/2"}, {"attempt": "2/2"}])
    assert "Nur ein Durchgang" not in de


def test_3_missing_power_profile_is_unknown(tmp_path):
    de, en = report(tmp_path, power=None)
    assert "Energieprofil unbekannt" in de and "power profile unknown" in en


@pytest.mark.parametrize("line, want", [
    ("GUID des Energieschemas: 381b4222-f694-41f0-9685-ff5bb260df2e  (Ausbalanciert)", "balanced"),
    ("Power Scheme GUID: 8C5E7FDA-E8BF-4A96-9A85-A6E23A8C635C  (High performance)", "performance"),
    ("Power Scheme GUID: a1841308-3541-4fab-bc81-f71556f20b4a  (Power saver)", "power-saver"),
    ("Power Scheme GUID: 11111111-2222-3333-4444-555555555555  (My laptop)", "My laptop"),
    ("", None),
])
def test_3_windows_power_scheme(line, want):
    """The name in the output is translated by Windows, the GUID is not."""
    from atelier.detect.windows import power_scheme

    assert power_scheme(line) == want


def test_4_own_time_limits_are_named(tmp_path):
    de, en = report(tmp_path, [{"timeout_s": 300}, {"task_id": "anim.monster_blink", "suite": "D", "timeout_s": 600}])
    assert "Eigenes Zeitlimit: anim.monster_blink 600 s. Sonst gelten 300 s." in de
    assert "Own time limit: anim.monster_blink 600 s. Otherwise 300 s apply." in en


def test_4_same_limit_everywhere_needs_no_note(tmp_path):
    de, _ = report(tmp_path, [{"timeout_s": 300}])
    assert "Eigenes Zeitlimit" not in de


def test_5_missing_quant_is_unknown(tmp_path):
    de, en = report(tmp_path, [{"quant": None}])
    assert '<span class="sd">unbekannt' in de and '<span class="sd">unknown' in en


def test_5_newer_formats_have_a_name():
    from atelier.detect.gguf import FILE_TYPES, quant_from_name

    assert quant_from_name("bonsai-TQ1_0.gguf") == "TQ1_0"
    assert quant_from_name("model-Q4_K_M.gguf") == "Q4_K_M"
    want = {21: "Q2_K_S", 22: "IQ3_XS", 24: "IQ1_S", 27: "IQ3_M", 28: "IQ2_S", 29: "IQ2_M", 31: "IQ1_M",
            36: "TQ1_0", 37: "TQ2_0", 39: "NVFP4", 40: "Q1_0", 41: "Q2_0"}
    assert {k: FILE_TYPES.get(k) for k in want} == want


def test_9_other_jury_is_named(tmp_path):
    de, en = report(tmp_path, verdicts=[{"attempt_key": "k0", "task_id": "logic.type_damage", "jury_model": "m1"}])
    assert "Statt der festen Jury jury-qwen3-vl-8b hat m1 bewertet." in de
    assert "bench models pull jury-qwen3-vl-8b" in de
    assert "m1 judged instead of the fixed jury jury-qwen3-vl-8b." in en


@pytest.mark.parametrize("jury", [{"jury_model": "jury-qwen3-vl-8b"}, {"jury_model": "gpt", "cloud": True}])
def test_9_fixed_or_cloud_jury_needs_no_note(tmp_path, jury):
    de, _ = report(tmp_path, verdicts=[{"attempt_key": "k0", "task_id": "logic.type_damage", **jury}])
    assert "Statt der festen Jury" not in de


def test_9_missing_image_part_is_named(tmp_path):
    row = {"task_id": "vision.sprite_error", "status": "unsupported", "score": None}
    de, en = report(tmp_path, [row], artist={"image_part": False})
    assert "Zu m1 fehlt die Bilddatei (mmproj). Bild-Aufträge konnten nicht laufen." in de
    assert "m1 has no image file (mmproj). Image tasks could not run." in en


@pytest.mark.parametrize("artist", [{}, {"image_part": True}])
def test_9_no_guess_about_the_image_part(tmp_path, artist):
    de, _ = report(tmp_path, [{"task_id": "vision.sprite_error", "status": "unsupported", "score": None}], artist=artist)
    assert "Bilddatei" not in de


def test_9_the_run_itself_writes_the_image_part():
    """The rule is worth nothing when no run stores the value."""
    import inspect

    from atelier.runner import Session

    assert 'meta["image_part"]' in inspect.getsource(Session) and 'row["timeout_s"]' in inspect.getsource(Session)


TUNED = {"chosen": {"load_mode": "mmap", "ncmoe": 0, "kv": "f16"}, "objective": "x", "trials": [
    {"load_mode": "mmap", "ncmoe": 0, "kv": "f16", "turn_s": 10.0, "ok": True},
    {"load_mode": "mmap", "ncmoe": 0, "kv": "q8_0", "turn_s": 10.5, "ok": True},
    {"load_mode": "none", "ncmoe": 0, "kv": "f16", "ok": False, "error": "OOM"}]}


def test_13_the_measured_choices_are_shown(tmp_path):
    de, en = report(tmp_path, artist={"tuning": TUNED})
    assert "KV q8_0: 5 % langsamer" in de and "-lm none: lief nicht" in de
    assert "KV q8_0: 5 % slower" in en and "-lm none: did not run" in en


STEPS = [{"change": 0.12, "move": [0, 0]}, {"change": 0.0, "move": [0, -2]}, {"change": 0.0, "move": [0, 0]}]  # as animation.py writes them


def test_14_measured_motion_stands_beside_the_jury(tmp_path):
    row = {"task_id": "anim.monster_blink", "suite": "D", "frame_diffs": STEPS}
    v = {"attempt_key": "k0", "task_id": "anim.monster_blink", "jury_model": "jury-qwen3-vl-8b",
         "begruendung": "Alle Frames sind identisch."}
    de, en = report(tmp_path, [row], verdicts=[v])
    assert "gemessene Änderung pro Bild: 12 % / 0 % + 2 px / 0 %" in de and "Jury widerspricht der Messung" in de
    assert "measured change per frame: 12 % / 0 % + 2 px / 0 %" in en and "jury contradicts the measurement" in en


def test_14_no_contradiction_without_motion(tmp_path):
    row = {"task_id": "anim.monster_blink", "suite": "D", "frame_diffs": [{"change": 0.0, "move": [0, 0]}] * 2}
    v = {"attempt_key": "k0", "task_id": "anim.monster_blink", "jury_model": "jury-qwen3-vl-8b",
         "begruendung": "Alle Frames sind identisch."}
    de, _ = report(tmp_path, [row], verdicts=[v])
    assert "Jury widerspricht der Messung" not in de
