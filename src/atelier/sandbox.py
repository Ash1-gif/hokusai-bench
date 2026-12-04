"""Run model-written code in a separate process: temp folder, time and memory limits, no network."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SandboxResult:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool
    network_isolated: bool


def _limits(mem_mb: int, cpu_s: int):  # pragma: no cover - runs in child
    def apply() -> None:
        import resource

        # macOS refuses RLIMIT_AS (and may refuse others): each limit is applied where the system
        # allows it; the time limit in run_python still holds everywhere.
        for name, value in (("RLIMIT_AS", mem_mb * 2**20), ("RLIMIT_DATA", mem_mb * 2**20),
                            ("RLIMIT_CPU", cpu_s), ("RLIMIT_FSIZE", 50 * 2**20)):
            try:
                resource.setrlimit(getattr(resource, name), (value, value))
            except (AttributeError, ValueError, OSError):
                pass
    return apply


_netns_ok: bool | None = None


def netns_available() -> bool:
    global _netns_ok
    if _netns_ok is None:
        _netns_ok = False
        if sys.platform.startswith("linux") and shutil.which("unshare"):
            try:
                _netns_ok = subprocess.run(["unshare", "-rn", "true"], capture_output=True,
                                           timeout=5).returncode == 0
            except (OSError, subprocess.SubprocessError):
                pass
    return _netns_ok


def run_python(files: dict[str, str], entry: str, timeout_s: float = 60, mem_mb: int = 1024) -> SandboxResult:
    """Write files into a fresh temp dir and run `python entry` there."""
    with tempfile.TemporaryDirectory(prefix="atelier-sandbox-") as tmp:
        for name, content in files.items():
            Path(tmp, name).write_text(content, encoding="utf-8")
        # -X utf8: the model's prints must not crash on a cp1252 pipe (Windows). The packaged core
        # sets UTF-8 itself (packaging/entry.py) and does not take -X.
        utf8 = [] if getattr(sys, "frozen", False) else ["-X", "utf8"]
        cmd = [sys.executable, *utf8, "-E", "-s", "-B", entry]
        isolated = netns_available()
        if isolated:
            cmd = ["unshare", "-rn", *cmd]
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONHASHSEED": "0", "HOME": tmp,
               "PYTHONDONTWRITEBYTECODE": "1"}
        kwargs = {}
        if sys.platform != "win32":
            kwargs["preexec_fn"] = _limits(mem_mb, int(timeout_s) + 5)
        try:
            p = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, encoding="utf-8",
                               errors="replace",
                               timeout=timeout_s, **kwargs)
            return SandboxResult(p.returncode, p.stdout[-20000:], p.stderr[-5000:], False, isolated)
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            return SandboxResult(None, out[-20000:], "Zeitlimit überschritten", True, isolated)
