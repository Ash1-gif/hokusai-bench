"""The packaged core (packaging/entry.py) must not hand its own libraries to other programs such as Blender."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("packaged_entry", Path(__file__).resolve().parents[1] / "packaging/entry.py")
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="LD_LIBRARY_PATH is a Linux matter")
@pytest.mark.parametrize("before, after", [(None, None), ("/opt/cuda/lib", "/opt/cuda/lib"), ("/tmp/.mount_x/usr/lib:/opt/cuda/lib", "/opt/cuda/lib"), ("/tmp/.mount_x/usr/lib", None)])
def test_children_get_the_library_path_from_before(monkeypatch, before, after):
    monkeypatch.setenv("APPDIR", "/tmp/.mount_x")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/app/core/_internal")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    if before:
        monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", before)
    entry.clean_library_path()
    assert os.environ.get("LD_LIBRARY_PATH") == after
