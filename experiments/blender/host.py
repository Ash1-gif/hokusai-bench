"""Start headless Blender in a sandbox and talk to worker.py.

Sandbox: own process, temporary HOME and working folder, --factory-startup (no user add-ons or
preferences), time limit per command, and on Linux no network (unshare -rn).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import queue
from pathlib import Path

WORKER = Path(__file__).with_name("worker.py")


class BlenderError(RuntimeError):
    pass


class Blender:
    def __init__(self, binary: str | None = None, timeout_s: float = 60):
        self.binary = binary or shutil.which("blender")
        if not self.binary:
            raise BlenderError("Blender nicht gefunden")
        self.timeout_s = timeout_s
        self.tmp = Path(tempfile.mkdtemp(prefix="atelier-blender-"))
        self.proc: subprocess.Popen | None = None
        self.lines: queue.Queue[str] = queue.Queue()
        self.version = None

    def start(self) -> "Blender":
        cmd = [self.binary, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(WORKER)]
        if sys.platform.startswith("linux") and shutil.which("unshare"):
            cmd = ["unshare", "-rn", *cmd]
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "DISPLAY", "WAYLAND_DISPLAY",
                                                           "XDG_RUNTIME_DIR")}
        env["HOME"] = str(self.tmp)
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     cwd=self.tmp, env=env, text=True, bufsize=1)
        threading.Thread(target=self._pump, daemon=True).start()
        ready = self._read(120)
        self.version = ready.get("version")
        return self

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
            raise BlenderError(f"Blender antwortet nicht innerhalb von {timeout:.0f} s (abgebrochen)") from None

    def call(self, cmd: dict, timeout: float | None = None) -> dict:
        if not self.proc or self.proc.poll() is not None:
            raise BlenderError("Blender läuft nicht (mehr)")
        assert self.proc.stdin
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
