"""Long orders: first a plan that the user can change, then one part after the other.

Local models get lost when a talk grows long. So every part starts with a fresh talk that holds only the goal, the plan, what the earlier
parts left behind, and this part. A part counts as finished when its check passes, and Volta runs that check itself.
The plan stands in <chat>/plan.json, so it goes on at the same place after a stop or a crash.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from atelier.volta import tools as T

MOST = 12  # parts
TRIES = 3  # how often a part may repair itself after a failed check
READING = {"list_files", "search", "read_file", "outline", "web_search", "web_fetch", "ask_user", "note"}
SUBMIT = {"type": "function", "function": {"name": "submit_plan", "description": "Hand in the finished plan. The user reads it, can change it, and starts it.", "parameters": {
    "type": "object", "required": ["parts"], "properties": {"parts": {"type": "array", "description": f"Two to {MOST} parts in order", "items": {"type": "object", "required": ["title", "todo", "check"], "properties": {
        "title": {"type": "string", "description": "What stands at the end of this part, at most 8 words"},
        "todo": {"type": "string", "description": "What to do, with the names of files and functions. Whoever does it sees only this text and the files"},
        "check": {"type": "string", "description": "One command that ends by itself and fails when the part is not right, for example the tests. Empty if there is none"}}}}}}}}
WANTED = """

(The user wants a plan first. Do not change anything yet, you can only read now. Look at what you need, ask with ask_user only if the answer changes the plan, then call submit_plan.
- Every part leaves the project in a state that runs, and can be checked alone.
- A part is small enough for a few files. Small orders need only two or three parts.
- Together the parts reach the whole goal. The last one makes it usable for the user, and its check uses it the way the user would, for example the commands of the program.
- Later parts are done without this talk. So write into todo everything they need: names, formats, decisions.
- The check proves what the part does: real tests, or the program itself with an example. An import or a print of OK proves nothing. If a test is the check, writing it belongs into todo.
- If a skill or the rules of the project say how something is run, copy that command letter by letter into the check, with its whole path and all variables. A shorter form does not work on this PC.
- The check uses only what exists after its part. It has no network and starts no server that keeps running.
- Write title and todo in the language of the user.)"""
EXACT = "\n\n(You are planning: copy the commands from here letter by letter into the checks of the plan and into todo.)"
AGAIN = "Now hand in the plan with submit_plan. Text alone does not reach the user."


def clean(parts: Any) -> list[dict[str, Any]]:
    """Parts from the model or from the user."""
    out = []
    for p in parts if isinstance(parts, list) else []:
        if isinstance(p, str):
            p = {"title": p}
        if not isinstance(p, dict):
            continue
        title, todo, check = (str(p.get(k) or "").strip() for k in ("title", "todo", "check"))
        if title or todo:
            out.append({"title": (title or todo)[:120], "todo": todo[:4000], "check": check[:500], "state": "open", "note": ""})
    if not out:
        raise T.ToolError("parts is empty. Give each part a title, a todo and a check")
    if len(out) > MOST:
        raise T.ToolError(f"at most {MOST} parts. Join small ones")
    return out


class Plan:
    def __init__(self, path: Path):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
            for p in self.data["parts"]:  # cut off while it worked
                p["state"] = "open" if p["state"] == "now" else p["state"]
            self.data["state"] = "stopped" if self.data["state"] == "run" else self.data["state"]
        except (OSError, ValueError, KeyError, TypeError):
            self.data = {}

    def __bool__(self) -> bool:
        return bool(self.data)

    @property
    def parts(self) -> list[dict[str, Any]]:
        return self.data.get("parts") or []

    def write(self) -> None:
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        new.replace(self.path)

    def start(self, id: str, goal: str, parts: Any, found: list[str] | None = None) -> None:
        self.data = {"id": id, "goal": goal, "state": "wait", "parts": clean(parts), "said": [], "found": list(found or [])}
        self.write()

    def change(self, parts: Any) -> None:
        """The user's version. What is finished stays as it is."""
        done = [p for p in self.parts if p["state"] in ("done", "skipped")]
        new = clean(parts) if parts else []
        self.data["parts"] = done + new
        self.write()

    def next(self) -> int | None:
        return next((i for i, p in enumerate(self.parts) if p["state"] not in ("done", "skipped")), None)

    def brief(self, i: int) -> str:
        """All that a part knows about the rest."""
        p, lines = self.parts[i], []
        for n, x in enumerate(self.parts, 1):
            state = "finished" if x["state"] == "done" else "left out by the user" if x["state"] == "skipped" else "this is your part" if n == i + 1 else "comes later, not now"
            lines.append(f"{n}. {x['title']} ({state})" + (f"\n   Result: {x['note']}" if x["note"] and x["state"] == "done" else ""))
        last = not any(x["state"] == "open" for x in self.parts[i + 1:])
        said = "".join(f"\n- {x}" for x in self.data.get("said") or [])
        found = "".join(f"\n- {x}" for x in self.data.get("found") or [])
        return (f"The goal of the user:\n{self.data['goal']}\n\nThe plan, agreed with the user:\n" + "\n".join(lines) + (f"\n\nThe user said meanwhile:{said}" if said else "") + (f"\n\nYour notes so far:{found}" if found else "")
                + f"\n\nDo part {i + 1} now, and only this part: {p['title']}\n{p['todo']}"
                + (f"\n\nAt the end Volta runs this check, it has to pass: {p['check']}" if p["check"] else "")
                + ("\n\nNothing comes after this part. Before you end, go through the goal of the user point by point and try each one the way the user would, for example start the program with real arguments. "
                   "Tests of single functions are not enough. Build what is missing. Then say in a few sentences what works and how to use it. No NEXT line." if last else
                   "\n\nWhen it is done, say in two or three sentences what stands now and what the next parts must know, such as names, formats and commands. Then end. Do not ask whether to go on and do not start the next part, Volta does that. No NEXT line."))

    def report(self) -> str:
        return "\n".join(f"{'✓' if p['state'] == 'done' else '–' if p['state'] == 'skipped' else '·'} {p['title']}" + (f": {p['note']}" if p["note"] else "") for p in self.parts)
