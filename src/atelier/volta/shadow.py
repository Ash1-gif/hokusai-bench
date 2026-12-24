"""The state of the project before and after each order, so a whole order can be taken back, also what commands changed.

Kept as Git trees in an own hidden repository next to the chats. The repository of the project is never touched.
Files the project ignores (.gitignore) and build folders are not included.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from atelier.volta import tools as T

MOST = 300_000_000  # bytes; larger projects get no states
FILES = 15_000


class Shadow:
    def __init__(self, root: Path, home: Path):
        self.root, self.dir = root, home / "states.git"
        self.git = shutil.which("git", path=T.search_path())

    def call(self, *args: str, text: str | None = None, index: str = "index") -> str:
        env = {k: v for k, v in T.clean_env().items() if not k.startswith("GIT_")}
        env |= {"GIT_DIR": str(self.dir), "GIT_WORK_TREE": str(self.root), "GIT_INDEX_FILE": str(self.dir / index),
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
        p = subprocess.run([self.git, "-c", "core.quotePath=false", "-c", "core.autocrlf=false", "-c", "core.fsmonitor=false", *args], cwd=self.root, env=env,
                           input=(text or "").encode("utf-8", "surrogateescape"), capture_output=True, timeout=120,
                           **({"creationflags": 0x0800_0000} if sys.platform == "win32" else {}))
        if p.returncode:
            raise OSError(p.stderr.decode("utf-8", "replace").strip()[:300])
        return p.stdout.decode("utf-8", "surrogateescape")

    def take(self) -> str:
        """Id of the state right now, or nothing where that is not possible."""
        try:
            if not self.git:
                return ""
            every = T.files(self.root)
            if len(every) > FILES or sum(f.lstat().st_size for f in every) > MOST:
                return ""
            if not (self.dir / "HEAD").exists():
                self.dir.mkdir(parents=True, exist_ok=True)
                self.call("init", "-q")
                (self.dir / "info").mkdir(exist_ok=True)
                (self.dir / "info" / "exclude").write_text("".join(f"{s}/\n" for s in sorted(T.SKIP)), encoding="utf-8")
                (self.dir / "info" / "attributes").write_text("* -text -filter -ident -working-tree-encoding\n", encoding="utf-8")  # bytes as they are
            self.call("add", "-A", "--ignore-errors", ".")
            return self.call("write-tree").strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    def between(self, a: str, b: str) -> dict[str, str]:
        """{path: A | M | D | T} from state a to state b."""
        parts = self.call("diff-tree", "-r", "-z", "--no-renames", "--name-status", a, b).split("\0")
        return {p: s for s, p in zip(parts[::2], parts[1::2]) if p}

    def back(self, before: str, after: str) -> list[str]:
        """Put the files of one order back. Refuses when one of them changed later."""
        changed = self.between(before, after)
        now = self.take()
        if not now:
            raise T.ToolError("the project is too large by now to compare it")
        if later := sorted(set(changed) & set(self.between(after, now))):
            raise T.ToolError(f"{', '.join(later[:5])} changed after this order. Undo the later order first")
        for path in changed:
            if not (self.root / path).parent.resolve().is_relative_to(self.root):
                raise T.ToolError(f"{path} leads out of the project")
        old = [p for p, s in changed.items() if s != "A"]
        if old:
            self.call("read-tree", before, index="back")
            self.call("checkout-index", "-f", "-z", "--stdin", text="\0".join(old) + "\0", index="back")
        for path in (p for p, s in changed.items() if s == "A"):
            f = self.root / path
            f.unlink(missing_ok=True)
            for d in f.parents:
                if d == self.root:
                    break
                try:
                    d.rmdir()  # only when empty
                except OSError:
                    break
        return sorted(changed)
