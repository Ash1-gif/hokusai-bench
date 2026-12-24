"""The command `hokusai` that the installed app writes."""

import subprocess
import sys

import pytest

from atelier import shortcut as S


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(S, "folder", lambda: tmp_path / "bin")
    monkeypatch.setattr(S.shutil, "which", lambda name: None)
    monkeypatch.delenv("APPIMAGE", raising=False)
    return tmp_path


def test_written_once_and_never_over_a_foreign_file(home):
    first = S.make()
    assert first["new"] and not first["known"] and not S.make()["new"]
    file = next((home / "bin").iterdir())
    file.write_text("something else")
    assert S.make()["path"] == "" and file.read_text() == "something else"


def test_another_hokusai_comes_first(home, monkeypatch):
    monkeypatch.setattr(S.shutil, "which", lambda name: "/usr/bin/hokusai")
    assert S.make()["path"] == "" and not (home / "bin").exists()


def test_nothing_from_the_source_code(home, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False)
    assert S.make()["path"] == ""


def test_it_starts_the_core(home, monkeypatch):
    windows = sys.platform == "win32"
    core = home / "My Apps" / ("core.cmd" if windows else "core")
    core.parent.mkdir()
    core.write_text("@echo %*\r\n" if windows else '#!/bin/sh\necho "$@"\n')
    core.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(core))
    monkeypatch.setenv("LOCALAPPDATA", str(home))
    out = subprocess.run([S.make()["path"], "a b"], capture_output=True, text=True, timeout=20).stdout
    assert out.replace('"', "").strip() == "hokusai a b"
    if not windows:
        monkeypatch.setenv("APPIMAGE", str(core))
        assert subprocess.run([S.make()["path"], "x"], capture_output=True, text=True, timeout=20).stdout.strip() == "terminal x"
