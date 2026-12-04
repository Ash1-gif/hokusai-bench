"""llama.cpp download: build choice and safe unpacking (no network)."""

import io
import tarfile
import zipfile

import pytest

from atelier import llamacpp


def test_build_list_and_choice(monkeypatch):
    meta = llamacpp.builds()
    assert meta["tag"] and all(len(b.sha256) == 64 for b in meta["builds"])
    for os_, arch, want in (("windows", "x64", "vulkan"), ("linux", "x64", "vulkan"), ("macos", "arm64", "metal"),
                            ("macos", "x64", "cpu")):
        monkeypatch.setattr(llamacpp, "this_os", lambda o=os_: o)
        monkeypatch.setattr(llamacpp, "this_arch", lambda a=arch: a)
        assert llamacpp.choose().backend == want
    monkeypatch.setattr(llamacpp, "this_os", lambda: "windows")
    monkeypatch.setattr(llamacpp, "this_arch", lambda: "x64")
    assert llamacpp.choose("cpu").file.endswith("win-cpu-x64.zip")
    assert llamacpp.choose("metal") is None


def test_unpack_refuses_escape(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../evil.txt", "x")
    with pytest.raises(RuntimeError):
        llamacpp._extract(bad, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()

    tbad = tmp_path / "bad.tar.gz"
    with tarfile.open(tbad, "w:gz") as t:
        info = tarfile.TarInfo("../evil2.txt")
        info.size = 1
        t.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(tarfile.TarError):
        llamacpp._extract(tbad, tmp_path / "out2")
    assert not (tmp_path / "evil2.txt").exists()


def test_unpack_finds_server(tmp_path):
    good = tmp_path / "good.tar.gz"
    with tarfile.open(good, "w:gz") as t:
        info = tarfile.TarInfo(f"llama-b1/llama-server{llamacpp.EXE}")
        info.size = 2
        t.addfile(info, io.BytesIO(b"#!"))
    llamacpp._extract(good, tmp_path / "out")
    assert llamacpp.bin_dir(tmp_path / "out") == tmp_path / "out" / "llama-b1"
