"""Runs world.py on one copy of the project, shut off: no network, no home folder, read-only system, limits on time and memory."""
import json
import os
import resource
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def copy(to: Path) -> Path:
    shutil.rmtree(to, ignore_errors=True)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(REPO / "src/atelier", to / "src/atelier", ignore=skip)
    shutil.copytree(REPO / "tests", to / "tests", ignore=skip)
    return to


def _limit():
    resource.setrlimit(resource.RLIMIT_AS, (3 * 2**30,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))


def world(copy_dir: Path, *args: str, timeout: float = 60) -> dict | None:
    """None: did not finish or printed no result."""
    home, base = str(Path.home()), Path(sys.base_prefix).resolve()
    cmd = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", home, "--tmpfs", "/tmp", "--tmpfs", "/run"]
    for p in {REPO / ".venv", base}:
        cmd += ["--ro-bind", str(p), str(p)]
    link = Path(sys.executable).readlink() if Path(sys.executable).is_symlink() else None
    if link and str(link.parent.parent) != str(base) and str(link).startswith(home):
        cmd += ["--ro-bind", str(link.parent.parent), str(link.parent.parent)]
    cmd += ["--ro-bind", str(copy_dir), "/tmp/world", "--ro-bind", str(HERE / "world.py"), "/tmp/world.py", "--unshare-all", "--die-with-parent", "--clearenv",
            "--setenv", "WORLD", "/tmp/world", "--setenv", "HOME", "/tmp", "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--setenv", "PYTHONHASHSEED", "0",
            "--setenv", "LANG", "C.UTF-8", "--setenv", "PATH", os.environ["PATH"], "--chdir", "/tmp", sys.executable, "/tmp/world.py", *args]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, preexec_fn=_limit)
        return json.loads(p.stdout) if p.returncode == 0 else {"error": p.stderr[-1500:]}
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        return None
