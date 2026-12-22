"""Start headless Blender in a sandbox and talk to worker.txt (Python for Blender; .txt so that nothing imports it here).

Sandbox: own process, temporary home and working folder, --factory-startup (no add-ons or settings of the user),
time limit per command, and on Linux no network. Only our own code runs in there, the model writes data, not code.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from atelier.hub import tr

WORKER = Path(__file__).with_name("worker.txt")
KEEP_ENV = ("PATH", "LANG", "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP")


class BlenderError(RuntimeError):
    pass


def find_blender(cfg: dict | None = None) -> str | None:
    """ATELIER_BLENDER, then bench.toml ([paths] blender), then PATH, then the usual folders of Windows and macOS."""
    for wish in (os.environ.get("ATELIER_BLENDER"), ((cfg or {}).get("paths") or {}).get("blender")):
        if wish and Path(wish).expanduser().is_file():
            return str(Path(wish).expanduser())
    if found := shutil.which("blender"):
        return found
    if sys.platform == "win32":
        root = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
        version = lambda p: [int(n) for n in p.parent.name.split()[-1].split(".") if n.isdigit()]
        return next((str(p) for p in sorted(root.glob("Blender */blender.exe"), key=version, reverse=True)), None)
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            if (app := root / "Blender.app/Contents/MacOS/Blender").is_file():
                return str(app)
    return None


class Blender:
    def __init__(self, binary: str | None = None, timeout_s: float = 60):
        self.binary = binary or find_blender()
        if not self.binary:
            raise BlenderError(tr("Blender nicht gefunden", "Blender was not found"))
        self.timeout_s = timeout_s
        self.tmp = Path(tempfile.mkdtemp(prefix="atelier-blender-"))
        self.proc: subprocess.Popen | None = None
        self.lines: queue.Queue[str] = queue.Queue()
        self.version: str | None = None

    def start(self) -> "Blender":
        cmd = [self.binary, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(WORKER)]
        if sys.platform.startswith("linux") and shutil.which("unshare"):
            cmd = ["unshare", "-rn", *cmd]
        env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV}
        env["HOME"] = env["USERPROFILE"] = str(self.tmp)
        flags = {"creationflags": 0x0800_0000} if sys.platform == "win32" else {}  # no console window
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                                     env=env, text=True, encoding="utf-8", errors="replace", bufsize=1, **flags)
        threading.Thread(target=self._pump, daemon=True).start()
        self.version = self._read(120).get("version")
        return self

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _pump(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            if line.startswith("@@JSON "):
                self.lines.put(line[7:])

    def _read(self, timeout: float) -> dict:
        try:
            return json.loads(self.lines.get(timeout=timeout))
        except queue.Empty:
            self.stop()
            raise BlenderError(tr(f"Blender antwortet nicht innerhalb von {timeout:.0f} s", f"Blender did not answer within {timeout:.0f} s")) from None

    def call(self, cmd: dict, timeout: float | None = None) -> dict:
        if not self.alive():
            raise BlenderError(tr("Blender läuft nicht mehr", "Blender stopped"))
        assert self.proc and self.proc.stdin
        self.proc.stdin.write(json.dumps(cmd) + "\n")
        self.proc.stdin.flush()
        return self._read(timeout or self.timeout_s)

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=10)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def __enter__(self) -> "Blender":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
