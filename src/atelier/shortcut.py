"""The command `hokusai` for people who installed the app.

The .deb and .rpm bring /usr/bin/hokusai. Elsewhere the app writes a small starter into a folder the terminal knows.
It never replaces a file that it did not write itself.
"""

from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

MARK = "Written by the Hokusai app"


def text(core: str) -> str:
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        core = core.replace("%", "%%")
        if local and core.lower().startswith(local.lower() + "\\"):  # cmd reads umlauts in user names wrongly
            core = "%LOCALAPPDATA%" + core[len(local):]
        return f'@rem {MARK}\r\n@"{core}" hokusai %*\r\n'
    image = os.environ.get("APPIMAGE")  # its core lies in a folder that is only there while it runs
    return f"#!/bin/sh\n# {MARK}\nexec {shlex.quote(image) + ' terminal' if image else shlex.quote(core) + ' hokusai'} \"$@\"\n"


def folder() -> Path | None:
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        return Path(local) / "Microsoft" / "WindowsApps" if local else None  # in the PATH of every user
    if sys.platform == "darwin":
        for d in (Path("/opt/homebrew/bin"), Path("/usr/local/bin")):
            if d.is_dir() and os.access(d, os.W_OK):
                return d
    return Path.home() / ".local" / "bin"


def make() -> dict[str, object]:
    """{path, new, known}. known: a terminal finds it without further steps. Without a path there was nothing to do."""
    core, nothing = sys.executable, {"path": "", "new": False, "known": True}
    if not getattr(sys, "frozen", False) or core.startswith("/Volumes/") or "/AppTranslocation/" in core:  # the app still lies in its disk image
        return nothing
    where = folder()
    if not where:
        return nothing
    file = where / ("hokusai.cmd" if sys.platform == "win32" else "hokusai")
    other = shutil.which("hokusai")
    if other and Path(other) != file:
        return nothing  # from the package, or from uv
    want = text(core)
    try:
        have = file.read_bytes().decode("utf-8", "replace") if file.exists() or file.is_symlink() else ""
        if have and MARK not in have:
            return nothing
        if have != want:
            where.mkdir(parents=True, exist_ok=True)
            file.write_bytes(want.encode("utf-8"))
            if sys.platform != "win32":
                file.chmod(0o755)
    except OSError:
        return nothing
    paths = [os.path.normcase(p.rstrip("/\\")) for p in os.environ.get("PATH", "").split(os.pathsep)]
    return {"path": str(file), "new": not have, "known": os.path.normcase(str(where)) in paths}
