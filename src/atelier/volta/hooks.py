"""Hooks: commands of the user that run by themselves at fixed moments, for example a formatter after every change.

They stand in <data_dir>/volta/hooks.json, in the form of Claude Code, so hooks written for it work here too:
    {"hooks": {"PostToolUse": [{"matcher": "Edit|Write", "hooks": [{"type": "command", "command": "cargo fmt"}]}]}}
A group may also have "project": "/path", then it counts only there. A hook gets JSON on its standard input.
Exit code 2 says no: before a tool it stops the call, after a tool and at the end the model reads what the hook wrote.
Only this file counts. A project cannot bring its own hooks, because they run outside the sandbox with all rights of the user.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from atelier.volta import tools as T
from atelier.volta.mcp import save

SECONDS = 60
EVENTS = ("PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop", "Notification")
# key: (event, tools, words). The choices of the app and the terminal; everything else can be written into the file.
MOMENTS = {"after-edit": ("PostToolUse", "Edit|Write", "After a file changed"), "before-edit": ("PreToolUse", "Edit|Write", "Before a file changes"),
           "before-run": ("PreToolUse", "Bash", "Before a command runs"), "after-run": ("PostToolUse", "Bash", "After a command ran"),
           "order": ("UserPromptSubmit", "", "When you send an order"), "done": ("Stop", "", "When Volta is done"), "question": ("Notification", "", "When Volta asks you something")}
NAMES = {"edit_file": "Edit", "write_file": "Write", "read_file": "Read", "run": "Bash", "list_files": "Glob", "search": "Grep", "web_fetch": "WebFetch", "web_search": "WebSearch"}


def named(tool: str) -> str:
    """The name of a tool in Claude Code, which hooks are written for."""
    return NAMES.get(tool) or (f"mcp__{tool}" if "__" in tool else tool)


def given(root: Path, tool: str, a: dict[str, Any]) -> dict[str, Any]:
    """The arguments of a call, also under the names of Claude Code."""
    more = {"old": "old_string", "new": "new_string"} if tool == "edit_file" else {}
    out = {**a, **{new: a[old] for old, new in more.items() if old in a}}
    if tool in NAMES and a.get("path"):
        out["file_path"] = str(root / str(a["path"]))
    return out


class Hooks:
    def __init__(self, path: Path):
        self.path = path

    # -- the file ---------------------------------------------------------------------------
    def groups(self) -> dict[str, list[dict[str, Any]]]:
        if not self.path.is_file():
            return {}
        try:
            all = json.loads(self.path.read_text(encoding="utf-8")).get("hooks") or {}
            for groups in all.values():
                for g in groups:
                    re.compile(str(g.get("matcher") or ""))
                    [h["command"] for h in g["hooks"] if h.get("type", "command") == "command"]
            return all
        except (OSError, ValueError, KeyError, AttributeError, TypeError, re.error) as exc:
            raise T.ToolError(f"hooks.json cannot be read: {exc}") from None

    def shown(self) -> list[dict[str, Any]]:
        out = []
        for event, groups in self.groups().items():
            for i, g in enumerate(groups):
                for j, h in enumerate(g["hooks"]):
                    match = str(g.get("matcher") or "")
                    words = next((w for e, m, w in MOMENTS.values() if (e, m) == (event, match)), f"{event} {match}".strip())
                    out.append({"id": f"{event}:{i}:{j}", "when": words, "command": str(h.get("command") or h.get("type")), "project": Path(g["project"]).name if g.get("project") else "",
                                "on": not h.get("disabled"), "works": event in EVENTS and h.get("type", "command") == "command"})
        return out

    def add(self, when: str, command: str, project: str = "") -> None:
        command, all = command.strip(), self.groups()
        if command.startswith("{"):  # the JSON from a README or from the settings of Claude Code
            try:
                more = json.loads(command)
                more = more.get("hooks", more)
                new = {str(e): [{**g, "hooks": list(g["hooks"])} for g in groups] for e, groups in more.items()}
            except (ValueError, AttributeError, KeyError, TypeError) as exc:
                raise T.ToolError(f"This JSON holds no hooks: {exc}") from None
            if other := [e for e in new if e not in EVENTS]:
                raise T.ToolError(f"Volta does not know the moment {other[0]}. It knows {', '.join(EVENTS)}.")
        else:
            if when not in MOMENTS:
                raise T.ToolError(f"Choose when it runs: {', '.join(MOMENTS)}.")
            if not command:
                raise T.ToolError("The command is missing.")
            event, match, _ = MOMENTS[when]
            new = {event: [{**({"matcher": match} if match else {}), "hooks": [{"type": "command", "command": command}]}]}
        for event, groups in new.items():
            all.setdefault(event, []).extend({**g, **({"project": project} if project else {})} for g in groups)
        save(self.path, all, "hooks")

    def _at(self, id: str) -> tuple[dict, str, int, int]:
        all = self.groups()
        try:
            event, i, j = id.rsplit(":", 2)
            all[event][int(i)]["hooks"][int(j)]
            return all, event, int(i), int(j)
        except (ValueError, KeyError, IndexError):
            raise T.ToolError("This hook is not there any more.") from None

    def switch(self, id: str, on: bool) -> None:
        all, event, i, j = self._at(id)
        h = all[event][i]["hooks"][j]
        h.pop("disabled", None)
        if not on:
            h["disabled"] = True
        save(self.path, all, "hooks")

    def remove(self, id: str) -> None:
        all, event, i, j = self._at(id)
        del all[event][i]["hooks"][j]
        all[event] = [g for g in all[event] if g["hooks"]]
        save(self.path, {e: g for e, g in all.items() if g}, "hooks")

    # -- running ----------------------------------------------------------------------------
    def due(self, event: str, root: Path, tool: str = "") -> list[dict[str, Any]]:
        out = []
        for g in self.groups().get(event, []):
            match = str(g.get("matcher") or "")
            if g.get("project") and Path(g["project"]) != root:
                continue
            if tool and match not in ("", "*") and not any(re.fullmatch(match, n) for n in (tool, named(tool))):
                continue
            out += [h for h in g["hooks"] if not h.get("disabled") and h.get("type", "command") == "command"]
        return out

    def run(self, h: dict[str, Any], event: str, root: Path, data: dict[str, Any], stopped: Callable[[], bool] = lambda: False) -> tuple[str, str]:
        """("ok", what it adds), ("no", why) or ("bad", what went wrong). A broken hook never stops the work."""
        env = {**os.environ, "PATH": T.search_path(), "CLAUDE_PROJECT_DIR": str(root), "VOLTA_PROJECT_DIR": str(root)}
        how: dict[str, Any] = {"start_new_session": True} if sys.platform != "win32" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | 0x0800_0000}
        try:
            limit = max(1.0, min(600.0, float(h.get("timeout") or SECONDS)))
        except (TypeError, ValueError):
            limit = SECONDS
        with tempfile.TemporaryDirectory(prefix="volta-", ignore_cleanup_errors=True) as tmp:
            d = Path(tmp)
            (d / "in").write_text(json.dumps({"hook_event_name": event, "cwd": str(root), **data}, ensure_ascii=False), encoding="utf-8")
            with (d / "in").open("rb") as fin, (d / "out").open("wb") as fout, (d / "err").open("wb") as ferr:
                try:
                    p = subprocess.Popen(h["command"], shell=True, cwd=root, env=env, stdin=fin, stdout=fout, stderr=ferr, **how)  # noqa: S602 - the user wrote it
                except OSError as exc:
                    return "bad", str(exc)
                t0, why = time.monotonic(), ""
                while p.poll() is None:
                    why = "stopped" if stopped() else f"not finished after {limit:.0f} s" if time.monotonic() - t0 > limit else ""
                    if why:
                        if sys.platform == "win32":
                            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                        else:
                            os.killpg(p.pid, signal.SIGKILL)
                        p.wait()
                        return "bad", why
                    time.sleep(0.02)
            out, err = ((d / n).read_bytes()[:20000].decode("utf-8", "replace").strip() for n in ("out", "err"))
        if p.returncode == 2:
            return "no", (err or out or "no reason given")[:4000]
        if p.returncode:
            return "bad", (err or out or f"exit code {p.returncode}")[-400:]
        try:
            say = json.loads(out) if out.startswith("{") else {}
        except ValueError:
            say = {}
        if say:
            more = say.get("hookSpecificOutput") if isinstance(say.get("hookSpecificOutput"), dict) else {}
            if say.get("decision") == "block" or more.get("permissionDecision") == "deny":
                return "no", str(more.get("permissionDecisionReason") or say.get("reason") or "no reason given")[:4000]
            return "ok", str(more.get("additionalContext") or "")[:4000]
        return "ok", out[:4000] if event == "UserPromptSubmit" else ""
