"""Skills: short instructions for work that comes again, such as "how we make a release", in the format of Claude Code.

A skill is a folder with SKILL.md: name and description between two lines of ---, then the text. The model sees only the names and
descriptions and loads the text when it fits, so many skills cost little context. The user starts one with /name.
Places, the first one wins: <data_dir>/volta/skills, ~/.claude/skills, <project>/.volta/skills, <project>/.claude/skills.
A skill is text like AGENTS.md. It gives no rights: commands and changes are asked for as always.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from atelier.volta import tools as T

MOST = 24  # in the list the model sees
LONG = 16000  # characters of one text
TOOL = {"type": "function", "function": {"name": "skill", "description": "Load the instructions of a skill by its name. Do it first when one of the skills fits the order. With file: read another file of the skill.",
        "parameters": {"type": "object", "required": ["name"], "properties": {"name": {"type": "string", "description": "Name from the list of skills"}, "file": {"type": "string", "description": "A file the skill mentions, default SKILL.md"}}}}}
LEARN = ("Look at what we did in this chat and write it down as a skill for next time, in .volta/skills/<short-name>/SKILL.md. It starts with these lines:\n---\nname: <short-name>\n"
         "description: <when to use it, one sentence>\n---\nThen the steps, short, with the exact commands and files that worked and the mistakes to avoid. No secrets. Tell me its name at the end.")


def head(text: str) -> tuple[dict[str, str], str]:
    """The fields at the top and the rest. Only simple fields, no real YAML."""
    m = re.match(r"\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", text, re.S)
    if not m:
        return {}, text
    out: dict[str, str] = {}
    key = ""
    for line in m[1].splitlines():
        if f := re.match(r"([\w-]+):\s*(.*)", line):
            key = f[1].lower()
            out[key] = "" if f[2].strip() in (">", "|", ">-", "|-") else f[2].strip().strip("\"'")
        elif key and line.strip():
            out[key] = f"{out[key]} {line.strip()}".strip()
    return out, text[m.end():]


class Skills:
    def __init__(self, own: Path, root: Path):
        self.places = [(own, "yours"), (Path.home() / ".claude" / "skills", "Claude Code"), (root / ".volta" / "skills", "this project"), (root / ".claude" / "skills", "this project")]

    def all(self) -> list[dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for place, words in self.places:
            for f in sorted(place.glob("*/SKILL.md"))[:200] if place.is_dir() else []:
                try:
                    fields, _ = head(f.read_text(encoding="utf-8", errors="replace")[:LONG])
                except OSError:
                    continue
                name = re.sub(r"[^\w-]+", "-", fields.get("name") or f.parent.name).strip("-").lower()[:60]
                if name and name not in out:
                    out[name] = {"name": name, "about": " ".join(fields.get("description", "").split())[:600], "from": words, "folder": f.parent}
        return list(out.values())

    def list(self) -> str:
        """For the rules of the model."""
        some = self.all()[:MOST]
        return "\n\nSkills (load one with the tool skill when it fits the order):\n" + "\n".join(f"- {s['name']}: {s['about'][:220]}" for s in some) if some else ""

    def remind(self, loaded: set[str] = frozenset()) -> str:
        """At the end of an order. Small models overlook the list in the rules."""
        some = [s for s in self.all()[:MOST] if s["name"] not in loaded]
        if not some:
            return ""
        few = "\n".join(f"- {s['name']}: {s['about'][:160]}" for s in some) if len(some) <= 6 else ", ".join(s["name"] for s in some)
        return f"\n\n(Skills hold what is special about this project or this work. If one fits, load it with the tool skill before anything else:\n{few})"

    def find(self, name: str) -> dict[str, Any] | None:
        return next((s for s in self.all() if s["name"] == name.strip().lstrip("/").lower()), None)

    def read(self, name: str, file: str = "") -> str:
        s = self.find(name)
        if not s:
            raise T.ToolError(f"there is no skill {name}. Skills: {', '.join(x['name'] for x in self.all()[:MOST]) or 'none'}")
        folder = s["folder"].resolve()
        p = (folder / (file or "SKILL.md")).resolve()
        if not p.is_relative_to(folder) or not p.is_file() or (text := T.text_of(p)) is None:
            raise T.ToolError(f"the skill {s['name']} has no text file {file}")
        if file and file != "SKILL.md":
            return text[:LONG]
        more = [f.relative_to(folder).as_posix() for f in sorted(folder.rglob("*")) if f.is_file() and f.name != "SKILL.md" and not any(x.startswith(".") for x in f.relative_to(folder).parts)][:30]
        return head(text)[1].strip()[:LONG] + (f"\n\n(More files of this skill, read them with the field file: {', '.join(more)}. Commands cannot reach them: to run one, write it into the project first.)" if more else "")

    def order(self, text: str) -> str:
        """The text of a skill the user started with /name, for the model."""
        m = re.match(r"/([\w-]+)(?:\s+|\Z)", text)
        if not m or not self.find(m[1]):
            return ""
        return f"\n\n(The user started the skill {m[1].lower()}. Follow it:)\n{self.read(m[1])}"
