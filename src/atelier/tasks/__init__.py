"""Tasks ("Aufträge"): one TOML file each, plus a grader function.

A task file holds the prompt, settings and the grader name. Built-in tasks live next to
this module in A/, B/, C/. More folders can be added with [tasks] extra_dirs in bench.toml.
A custom grader is a Python file next to the task: grader = "file:my_grader.py" with a
function grade(task, outcome) -> Grade.
"""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atelier.tasks import variants

BUILTIN = Path(__file__).parent
SUITES = {"A": "Tempo", "B": "Qualität", "C": "Tool-Use", "D": "Pixel-Art", "E": "3D-Szenen", "F": "Vektor-Design"}


@dataclass
class Task:
    id: str
    version: int
    suite: str
    title: str
    kind: str = "chat"            # chat | tools | mcp | speed
    prompt: str = ""
    quick: bool = True
    level: str = "medium"         # easy | medium | hard; easy tasks only count as passed or not
    needs: list[str] = field(default_factory=list)
    max_tokens: int = 2048
    max_tokens_reasoning: int = 8192
    timeout_s: float | None = None
    grader: str = ""
    grader_args: dict[str, Any] = field(default_factory=dict)
    builder: str | None = None    # builds messages (image, long text)
    builder_args: dict[str, Any] = field(default_factory=dict)
    tools: list[str] = field(default_factory=list)
    max_steps: int = 8
    response_schema: dict[str, Any] | None = None
    path: str = ""
    hash: str = ""

    @property
    def key(self) -> str:
        return f"{self.id}@v{self.version}"


def load_task(path: Path) -> Task:
    raw = path.read_bytes()
    data = tomllib.loads(raw.decode("utf-8"))
    known = set(Task.__dataclass_fields__)
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"{path.name}: unbekannte Felder {sorted(unknown)}")
    task = Task(**data)
    digest = hashlib.sha256(raw)
    if task.level not in ("easy", "medium", "hard"):
        raise ValueError(f"{path.name}: unbekannte Stufe {task.level}")
    if task.id in variants.MAKERS:
        digest.update(Path(variants.__file__).read_bytes())
    grader = task.grader
    if grader.startswith("file:"):
        gpath = path.parent / grader[5:]
        digest.update(gpath.read_bytes())
    task.path = str(path)
    task.hash = digest.hexdigest()[:12]
    return task


def load_tasks(extra_dirs: list[str] | None = None) -> list[Task]:
    dirs = [BUILTIN / s for s in SUITES]
    dirs += [Path(d).expanduser() for d in (extra_dirs or [])]
    tasks: list[Task] = []
    seen: set[str] = set()
    for d in dirs:
        for path in sorted(d.glob("*.toml")):
            task = load_task(path)
            if task.id in seen:
                raise ValueError(f"Auftrag {task.id} doppelt vorhanden ({path})")
            seen.add(task.id)
            tasks.append(task)
    return tasks


def select(tasks: list[Task], suite_arg: str) -> tuple[list[Task], str]:
    """Return (tasks, mode). suite_arg: quick | standard | full | A,B,C | quick:A,E | standard:A,E.

    quick: short task list. standard: all tasks, but the run uses fewer repetitions and one
    reasoning mode (see cli). full: all tasks with the full protocol.
    """
    arg = suite_arg.strip()
    if arg.lower() == "quick":
        return [t for t in tasks if t.quick], "quick"
    if arg.lower().startswith("quick:"):
        chosen, _ = select(tasks, arg[6:])
        return [t for t in chosen if t.quick], "quick"
    if arg.lower() == "standard":
        return list(tasks), "standard"
    if arg.lower().startswith("standard:"):
        chosen, _ = select(tasks, arg[9:])
        return chosen, "standard"
    if arg.lower() == "full":
        return list(tasks), "full"
    items = [s.strip() for s in arg.split(",") if s.strip()]
    prefixes = [s for s in items if "." in s]  # task ids or id prefixes, e.g. canvas.monster
    wanted = {s.upper() for s in items if "." not in s}
    bad = wanted - set(SUITES)
    if bad:
        raise ValueError(f"Unbekannte Suite(n): {', '.join(sorted(bad))}")
    chosen = [t for t in tasks if t.suite in wanted or any(t.id.startswith(p) for p in prefixes)]
    if prefixes and not any(t.id.startswith(p) for t in tasks for p in prefixes):
        raise ValueError(f"Kein Auftrag beginnt mit: {', '.join(prefixes)}")
    return chosen, "full"
