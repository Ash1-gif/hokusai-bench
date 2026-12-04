"""Jury: verdicts are stored apart, matched to attempts, and shown in the report."""

import json
from pathlib import Path

from PIL import Image
from rich.console import Console

from atelier import jury
from atelier.client import Completion
from atelier.config import load_config
from atelier.tasks import load_tasks


class FakeClient:
    def __init__(self):
        self.calls = []

    def chat(self, messages, **kw):
        self.calls.append((messages, kw))
        return Completion(content=json.dumps({"beschreibung": "ein oranger Fuchs", "erkennbar": True,
                                              "punkte": 7, "begruendung": "Ohren und Flammenschwanz"}))


def _run_dir(tmp_path: Path) -> tuple[Path, dict]:
    tasks = {t.id: t for t in load_tasks(load_config()["tasks"].get("extra_dirs"))}
    t = tasks["canvas.monster_feuer"]
    (tmp_path / "works").mkdir()
    Image.new("RGBA", (32, 32), (239, 125, 87, 255)).save(tmp_path / "works" / "a.png")
    row = {"attempt_key": "m|k|off|1|", "model": "gptoss", "task_id": t.id, "task_version": t.version,
           "artifact": "works/a.png", "submitted_note": "Glutfuchs, Feuer"}
    old = dict(row, attempt_key="m|old", task_version=t.version - 1)
    (tmp_path / "runs.jsonl").write_text(json.dumps(old) + "\n" + json.dumps(row) + "\n", encoding="utf-8")
    return tmp_path, tasks


def test_pending_skips_old_versions_and_judged(tmp_path):
    run_dir, tasks = _run_dir(tmp_path)
    rows = jury.pending(run_dir, tasks)
    assert [r["attempt_key"] for r in rows] == ["m|k|off|1|"]
    client = FakeClient()
    assert jury.judge_all(client, run_dir, rows, tasks, "gemma4-26b-a4b", Console(quiet=True)) == 1
    v = jury.load_verdicts(run_dir)["m|k|off|1|"]
    assert v["punkte"] == 7 and v["score"] == 70.0 and v["self_judged"] is False
    assert jury.pending(run_dir, tasks) == []
    msg = client.calls[0][0][0]
    assert "Feuer-Fuchs" in msg["content"][0]["text"] and msg["content"][1]["type"] == "image_url"
