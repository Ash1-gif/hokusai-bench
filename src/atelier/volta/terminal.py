"""Volta as an app in the terminal: what is finished scrolls up, below stay the status and one line to type in.

Keys (reads the keyboard) → Line (the text being typed) → App (what happens) → Volta (studio.py, in a thread of its own).
In English like the desktop app. Without a real terminal, or with an order on the command line, studio.terminal() answers instead.
"""

from __future__ import annotations

import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator

from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.padding import Padding
from rich.text import Text

from atelier import __version__, update
from atelier.euler.studio import Refused

BLUE, FOAM, GOOD, BAD = "#4f9fd6", "#a9cfe6", "#5fc08b", "#e5806f"
COLORS = {"b": "#3d8fce", "f": "#e8f4fb", "l": "#96c7e6", "d": "#2668a0"}
# The Great Wave, two pixels per character. b: water, l: light water, f: foam, d: shadow
CLAW = """
.............ff...fff...ff........
..........ff.fffl.fff..lfffl.f....
.........ffffbbbllbbbbllffbbfff...
.........lfffbbbbbbbbbbbbbbbbfff..
......ff.lbbbbbbbbbbbbbbbbbbbbfff.
......fffbbbbbblbbbbbbbbbbbbbbbff.
.......lbbbbbblbbbbbbbbbbbflbbblf.
.......bbbbbblbbbbbbbbbbfffffbblff
......bbbbbblbbblbbbbbbffffffflff.
.....bbbbbblbbblbbbbbbflff.lff.ff.
....bbbbbblbbblbbbbbb..f.f..f...f.
...bbbbbblbbblbbblbbd....f........
..bbbbbblbbblbbblbbd........f.....
.lbbbbblbbblbbblbbbd..............
fbbbbblbbblbbblbbbbd.........f....
bbbbblbbblbbblbbblbdd.......flf..f
bbbblbbblbbbbbbblbbbdd.....lbblf.l
bbblbbblbbblbbblbbbbbdd..flbbbblfb
bbbbbblbbblbbbbbbbbbbbddlbbbbbbbbb
bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb""".strip().split("\n")


def pixels(rows: list[str]) -> list[Text]:
    """Pixel rows as text, two rows in one line."""
    out = []
    for up, low in zip(rows[::2], rows[1::2], strict=True):
        line = Text(no_wrap=True)
        for a, b in zip(up, low, strict=True):
            if a in COLORS and b in COLORS:
                line.append("▀", f"{COLORS[a]} on {COLORS[b]}")
            else:
                line.append("▀" if a in COLORS else "▄" if b in COLORS else " ", COLORS.get(a) or COLORS.get(b) or "")
        out.append(line)
    return out


def welcome(wide: int, lines: list[Text]) -> list[Text]:
    """The wave on the right, its water below, and the words in the sky on the left. A narrow terminal gets only the words."""
    words = max(x.cell_len for x in lines) + 5
    if wide < words + len(CLAW[0]):
        return lines
    wide = min(wide, 110)
    high, left = len(CLAW), wide - len(CLAW[0])
    rows = []
    for y in range(high):
        row = ""
        for x in range(left):
            swell = 1.6 + 3.6 * (1 - abs(math.sin(x * 0.19 + 0.6))) * (0.7 + 0.3 * math.sin(x * 0.31)) + 2.4 * max(0, x - left + 9) / 9
            under = y - (high - 1 - swell)
            row += "." if under < 0 else "f" if under < 1 else "l" if (x + 2 * y) % 11 == 0 else "b" if under < 3 else "d"
        rows.append(row + CLAW[y])
    out = pixels(rows)
    for i, words_ in enumerate(lines[:len(out) - 3], 1):
        out[i] = words_ + Text(" " * (left - words_.cell_len)) + out[i][left:]
    return out


def sea(wide: int, t: float, high: float) -> Text:
    """The line above the message as moving water. high: 0 to 1, how rough it is."""
    out = Text(no_wrap=True)
    for x in range(wide):
        y = 0.5 + 0.28 * math.sin(x * 0.21 - t * 2.6) + 0.22 * math.sin(x * 0.083 + t * 1.3)
        level = max(0, min(5, round(5 * high * y)))
        out.append("▁▂▃▄▅▆"[level], "#e8f4fb" if level >= 5 else "#96c7e6" if level == 4 else "#4f9fd6" if level >= 2 else "#2f78ad")
    return out


LEVELS = {"still": "off", "ripple": "short", "wave": "long", "great wave": "max"}
COMMANDS = {
    "/help": "List all commands", "/model": "Show the models, or choose one: /model 2", "/think": "How long it thinks: still, ripple, wave, great wave",
    "/ask": "Ask before each change", "/edit": "Change files without asking", "/mcp": "Tools of other programs: /mcp on NAME, /mcp off NAME",
    "/context": "How many tokens it can keep in mind: /context 64k, /context max", "/stats": "Tokens, speed and working time", "/diff": "What changed since the last commit", "/undo": "Take back the last change, /undo all the whole order",
    "/chats": "Earlier chats of this project: /chats 2 opens one", "/clear": "Start a new chat", "/unload": "Take the model out of the memory",
    "/review": "Look for mistakes in what changed", "/test": "Run the tests and repair what fails", "/update": "Install the latest version", "/quit": "Leave, also Ctrl+D"}
SAME = {"/new": "/clear", "/reset": "/clear", "/exit": "/quit", "/models": "/model", "/effort": "/think", "/cost": "/stats", "/usage": "/stats", "/tokens": "/context", "/max": "/context", "/resume": "/chats", "/git": "/diff"}
ORDERS = {"/review": "Review the changes that are not committed yet. Look for mistakes, missing tests and leftovers. Do not change anything, list what you find with file and line.",
          "/test": "Run the tests of this project. If something fails, find the cause and repair it."}
CODES = {"A": "up", "B": "down", "C": "right", "D": "left", "H": "home", "F": "end", "1~": "home", "4~": "end", "3~": "delete", "7~": "home", "8~": "end", "1;5C": "word right", "1;5D": "word left"}
PLAIN = {"\r": "enter", "\n": "newline", "\t": "tab", "\x7f": "back", "\x08": "back", "\x01": "home", "\x05": "end", "\x03": "stop", "\x04": "leave", "\x15": "wipe", "\x17": "word back", "\x0b": "cut"}


def keys(text: str) -> Iterator[tuple[str, str]]:
    """What came from the keyboard as (name, text). A paste is one piece, so its line breaks do not send anything."""
    i = 0
    while i < len(text):
        if text.startswith("\x1b[200~", i):
            end = text.find("\x1b[201~", i)
            yield "text", text[i + 6:end if end >= 0 else None].replace("\r\n", "\n").replace("\r", "\n")
            i = end + 6 if end >= 0 else len(text)
        elif m := re.compile(r"\x1b(?:\[|O)([0-9;]*[A-Za-z~])").match(text, i):
            if name := CODES.get(m[1]):
                yield name, ""
            i = m.end()
        elif text.startswith("\x1b\r", i):
            yield "newline", ""
            i += 2
        elif text[i] == "\x1b":
            yield "escape", ""
            i += 1
        elif text[i] in PLAIN:
            yield PLAIN[text[i]], ""
            i += 1
        elif text[i] < " ":
            i += 1
        else:
            m = re.compile(r"[^\x00-\x1f\x7f]+").match(text, i)
            yield "text", m[0]
            i = m.end()


class Line:
    """The text being typed, with cursor and history."""

    def __init__(self) -> None:
        self.text, self.at, self.old, self.back = "", 0, [], 0

    def set(self, text: str) -> None:
        self.text, self.at = text, len(text)

    def take(self) -> str:
        text = self.text.strip()
        if text and (not self.old or self.old[-1] != text):
            self.old.append(text)
        self.back = 0
        self.set("")
        return text

    def key(self, name: str, text: str = "") -> None:
        t, a = self.text, self.at
        if name in ("text", "newline"):
            new = text if name == "text" else "\n"
            self.text, self.at = t[:a] + new + t[a:], a + len(new)
        elif name == "back" and a:
            self.text, self.at = t[:a - 1] + t[a:], a - 1
        elif name == "delete":
            self.text = t[:a] + t[a + 1:]
        elif name in ("left", "right"):
            self.at = max(0, min(len(t), a + (1 if name == "right" else -1)))
        elif name == "word left":
            self.at = len(re.sub(r"\S*\s*\Z", "", t[:a]))
        elif name == "word right":
            self.at = a + re.compile(r"\s*\S*").match(t[a:]).end()
        elif name == "word back":
            new = re.sub(r"\S*\s*\Z", "", t[:a])
            self.text, self.at = new + t[a:], len(new)
        elif name == "home":
            self.at = 0
        elif name == "end":
            self.at = len(t)
        elif name == "wipe":
            self.set("")
        elif name == "cut":
            self.text = t[:a]
        elif name in ("up", "down") and self.old:
            self.back = max(0, min(len(self.old), self.back + (1 if name == "up" else -1)))
            self.set(self.old[-self.back] if self.back else "")


class Keys:
    """Reads single keys. The terminal goes back to normal at the end, also after an error."""

    def __enter__(self) -> "Keys":
        if sys.platform != "win32":
            import codecs
            import termios
            self.fd, self.decode = sys.stdin.fileno(), codecs.getincrementaldecoder("utf-8")("replace").decode
            self.before = termios.tcgetattr(self.fd)
            now = termios.tcgetattr(self.fd)
            now[0] &= ~(termios.ICRNL | termios.IXON)
            now[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG | termios.IEXTEN)
            termios.tcsetattr(self.fd, termios.TCSADRAIN, now)
            sys.stdout.write("\x1b[?2004h")
            sys.stdout.flush()
        return self

    def __exit__(self, *a: Any) -> None:
        if sys.platform != "win32":
            import termios
            sys.stdout.write("\x1b[?2004l")
            sys.stdout.flush()
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.before)

    def read(self, wait: float) -> list[tuple[str, str]]:
        """The keys pressed within `wait` seconds. Raises EOFError when the terminal is gone."""
        return list(keys(self._windows(wait) if sys.platform == "win32" else self._unix(wait)))

    def _unix(self, wait: float) -> str:
        import select
        text = ""
        while select.select([self.fd], [], [], wait)[0]:
            raw = os.read(self.fd, 65536)
            if not raw:
                raise EOFError
            text += self.decode(raw)
            pasting = "\x1b[200~" in text and "\x1b[201~" not in text
            wait = 1.0 if pasting else 0.02 if text.endswith("\x1b") else 0.0
        return text

    def _windows(self, wait: float) -> str:
        import msvcrt
        end, text = time.monotonic() + wait, ""
        while time.monotonic() < end and not msvcrt.kbhit():
            time.sleep(0.01)
        special = {"H": "\x1b[A", "P": "\x1b[B", "M": "\x1b[C", "K": "\x1b[D", "G": "\x1b[H", "O": "\x1b[F", "S": "\x1b[3~", "s": "\x1b[1;5D", "t": "\x1b[1;5C"}
        while msvcrt.kbhit():
            c = msvcrt.getwch()
            text += special.get(msvcrt.getwch(), "") if c in "\x00\xe0" else c
            if not msvcrt.kbhit():
                time.sleep(0.002)  # a paste comes key by key
        if text.count("\r") and len(text) > 2 and text.strip("\r"):  # line breaks inside a paste do not send
            return "\x1b[200~" + text.rstrip("\r") + "\x1b[201~" if "\r" in text.rstrip("\r") else text
        return text


class App:
    def __init__(self, cfg: dict, console: Console, model: str | None, mode: str, think: str, make: Callable[..., Any] | None = None):
        from atelier.volta.studio import Volta
        self.out, self.line, self.todo = console, Line(), queue.Queue()
        self.volta = (make or Volta)(cfg, self.say)
        self.model, self.mode, self.think = model, mode, think
        self.busy, self.phase, self.since = "", "", 0.0  # busy: the running command. phase: what it does now
        self.words, self.rate, self.tail = "", 0.0, ""
        self.asked: dict[str, Any] | None = None
        self.pick, self.files, self.ideas, self.over, self.again = 0, [], [], False, 0.0
        self.total = {"orders": 0, "tokens": 0, "seconds": 0, "full": None}
        self.best = "looking for models"
        self.shown: set[str] = set()  # changes whose lines were printed

    # -- what Volta says --------------------------------------------------------------------
    def put(self, what: Any) -> None:
        one = isinstance(what, Text) and what.no_wrap  # print() forgets this wish of the text
        self.out.print(what, no_wrap=one or None, overflow="ellipsis" if one else None)

    def flush(self) -> None:
        """The finished text moves up. Until then it grows above the line."""
        if words := self.words.strip():
            self.words = ""
            self.put(Padding(Markdown(words, code_theme="ansi_dark"), (0, 2, 1, 2)))

    def now(self, phase: str) -> None:
        if phase != self.phase:
            self.phase, self.since = phase, time.monotonic()

    def say(self, event: str, **e: Any) -> None:
        if event == "say":
            self.words = e["text"]
            return
        if event == "pace":
            self.rate = e.get("rate") or 0.0
            return self.now({"think": "Thinking", "write": "Writing"}.get(e["phase"], f"Preparing {e.get('name', '').replace('__', ': ')}"))
        if event in ("call", "used", "step", "ideas", "spent", "idle", "ask", "error", "plan", "task", "status"):
            self.flush()
        if handler := getattr(self, f"on_{event}", None):
            handler(e)

    def on_project(self, e: dict) -> None:
        self.shown.clear()
        self.ideas = []

    def on_files(self, e: dict) -> None:
        self.files = e["items"]

    def on_task(self, e: dict) -> None:
        self.ideas = []
        self.put(Text.assemble(("› ", f"bold {BLUE}"), (e["text"], "bold"), "\n"))

    def on_status(self, e: dict) -> None:
        self.now(f"Loading {e['model']}" if e["phase"] == "load" else "Thinking")

    def on_tail(self, e: dict) -> None:
        self.tail = str(e.get("text") or "").strip().splitlines()[-1:] and str(e["text"]).strip().splitlines()[-1]

    def on_call(self, e: dict) -> None:
        self.tail = ""
        self.now(f"{e['name'].replace('__', ': ')} {e.get('about') or ''}".strip())

    def on_used(self, e: dict) -> None:
        self.tail = ""
        color = {"ok": GOOD, "bad": BAD}.get(e["result"], "dim")
        about = Text(f" {e['about']}" if e.get("about") else "", style=FOAM)
        self.put(Text.assemble(("● ", color), (e["name"].replace("__", ": "), "bold"), about, no_wrap=True, overflow="ellipsis"))
        said = e.get("say") or {"ok": "Done", "bad": "Failed", "no": "You said no", "stop": "Stopped"}.get(e["result"], "")
        self.put(Text(f"  └ {said}" + (f" · {len(e['pictures'])} picture{'s' * (len(e['pictures']) != 1)}" if e.get("pictures") else ""), style=BAD if e["result"] == "bad" else "dim", no_wrap=True, overflow="ellipsis"))
        step = self.volta.agent.steps.get(e.get("step") or "", {}) if self.volta.agent else {}
        if step.get("diff") and e["result"] != "no" and step["id"] not in self.shown:
            self.shown.add(step["id"])
            self.diff(step["diff"], 14)
        self.put(Text(""))
        self.now("Thinking")

    def diff(self, diff: str, most: int) -> None:
        lines = [x for x in diff.split("\n") if x and not x.startswith(("---", "+++"))]
        for x in lines[:most]:
            self.put(Text(f"    {x}", style={"+": GOOD, "-": BAD, "@": BLUE}.get(x[0], "dim"), no_wrap=True, overflow="ellipsis"))
        if len(lines) > most:
            self.put(Text(f"    … {len(lines) - most} more lines, /diff shows all", style="dim"))

    def on_plan(self, e: dict) -> None:
        for i, p in enumerate(e["parts"]):
            self.put(Text(f"  {'✓' if i < e['done'] else '▸' if i == e['done'] else '·'} {p}", style="dim" if i < e["done"] else "bold" if i == e["done"] else ""))
        self.put(Text(""))

    def on_notice(self, e: dict) -> None:
        self.put(Text(f"  {e['message']}\n", style="yellow"))

    def on_error(self, e: dict) -> None:
        self.put(Text(f"  {e['message']}\n", style=BAD))

    def on_changed(self, e: dict) -> None:
        self.put(Text(f"  {e['count']} file{'s' * (e['count'] != 1)} changed: {', '.join(e['files'][:6])} · /undo all takes the order back", style="dim"))

    def on_spent(self, e: dict) -> None:
        self.total["orders"] += 1
        self.total["tokens"] += e["tokens"]
        self.total["seconds"] += e.get("seconds") or 0
        self.total["full"] = e.get("full") or self.total["full"]
        self.put(Text("  " + (f"{e['rate']:.1f} tok/s · " if e.get("rate") else "") + f"{e['tokens']:,} tokens · {e.get('seconds') or 0} s\n", style="dim"))

    def on_ideas(self, e: dict) -> None:
        self.ideas = e["items"]

    def on_ask(self, e: dict) -> None:
        self.pick = 0
        if e.get("diff"):
            self.diff(e["diff"], 40)
        self.asked = e

    def on_settled(self, e: dict) -> None:
        self.asked = None

    def on_mcp(self, e: dict) -> None:
        if e.get("problem"):
            self.on_error({"message": e["problem"]})
        for s in e["servers"]:
            state = {"ok": "running", "bad": "does not run", "off": "off", "idle": "starts with the next order"}.get(s["state"], s["state"])
            self.put(Text.assemble((f"  {s['name']}", "bold"), (f"  {s['where']} · {state}" + (f" · {len(s['tools'])} tools" if s["tools"] else "") + (f" · {s['say']}" if s["say"] else ""), "dim")))
        others = [f["name"] for f in e.get("found") or [] if f.get("name")]
        if not e["servers"]:
            self.put(Text("  No server connected yet.", style="dim"))
        if others:
            self.put(Text(f"  Your other programs know: {', '.join(others)}", style="dim"))
        self.put(Text("  Add one with /mcp add and its command, address or JSON.\n", style="dim"))

    # -- what the user does -----------------------------------------------------------------
    def options(self) -> list[tuple[str, str]]:
        """(label, answer) of the open question."""
        if not (q := self.asked):
            return []
        if q.get("open"):
            return [(c, c) for c in q["choices"]]
        if q.get("wait"):
            return [("Keep waiting", "yes"), ("Stop it", "no")]
        return [("Yes", "yes"), *([] if q.get("once") else [("Yes, and do not ask again in this session", "always")]), ("No", "no")]

    def answer(self, value: str) -> None:
        q, self.asked = self.asked, None
        self.put(Text.assemble(("? ", f"bold {BLUE}"), (q["text"], ""), (f"  {value}\n", f"bold {BLUE}")))
        self.volta.answers.put({"id": q["id"], "value": value})

    def matches(self) -> list[tuple[str, str]]:
        """What Tab can complete: a command, or a file after an @."""
        t = self.line.text
        if t.startswith("/") and " " not in t:
            return [(c, s) for c, s in COMMANDS.items() if c.startswith(t)]
        if m := re.search(r"(?:^|\s)@([^\s]*)\Z", t[:self.line.at]):
            want = m[1].lower()
            hits = [f for f in self.files if want in f.lower()]
            return [("@" + f, "") for f in sorted(hits, key=lambda f: (not f.rsplit("/", 1)[-1].lower().startswith(want), len(f)))[:6]]
        return []

    def press(self, name: str, text: str = "") -> None:
        if name == "stop" or name == "escape" and self.busy:
            if self.busy:
                self.volta.stop.set()
                self.now("Stopping")
            elif self.line.text:
                self.line.set("")
            elif time.monotonic() - self.again < 2:
                self.over = True
            else:
                self.again = time.monotonic()
            return
        if name == "leave":
            self.over = not self.line.text
            return
        if self.asked and not self.line.text:
            some = self.options()
            if name in ("up", "down") and some:
                self.pick = (self.pick + (1 if name == "down" else -1)) % len(some)
                return
            if name == "enter" and some:
                return self.answer(some[self.pick][1])
            for c in text if name == "text" and (not self.asked.get("open") or text.isdigit()) else "":
                if c.isdigit() and 0 < int(c) <= len(some):
                    return self.answer(some[int(c) - 1][1])
                if (value := {"y": "yes", "j": "yes", "n": "no"}.get(c.lower())) and not self.asked.get("open"):
                    return self.answer(value)
            if name == "text" and not self.asked.get("open"):
                return
        if name == "tab":
            if hits := self.matches():
                word = hits[0][0]
                head = "" if word.startswith("/") else re.sub(r"@\S*\Z", "", self.line.text[:self.line.at])
                rest = self.line.text[self.line.at:]
                self.line.text, self.line.at = head + word + " " + rest, len(head + word) + 1
            elif not self.line.text and self.ideas:
                self.line.set(self.ideas[0])
            return
        if name != "enter":
            return self.line.key(name, text)
        if self.line.text.endswith("\\"):  # a backslash before Enter: a new line
            self.line.key("back")
            return self.line.key("newline")
        if text := self.line.take():
            self.enter(text)

    def enter(self, text: str) -> None:
        if self.asked and self.asked.get("open"):
            return self.answer(text)
        word, _, rest = text.partition(" ")
        word = SAME.get(word, word)
        if word in ORDERS:
            text = ORDERS[word] + (f"\n{rest}" if rest else "")
        elif word in COMMANDS:
            return self.command(word, rest.strip())
        elif re.fullmatch(r"/[a-z]+", word):
            return self.on_error({"message": f"There is no command {word}. /help lists them all."})
        if self.busy == "task":
            self.put(Text.assemble(("› ", f"bold {BLUE}"), (text, "bold"), ("  Volta reads it before the next step\n", "dim")))
            return self.volta.at_once({"op": "note", "text": text})
        if text.isdigit() and 0 < int(text) <= len(self.ideas):
            text = self.ideas[int(text) - 1]
        self.send({"op": "task", "text": text, "model": self.model, "mode": self.mode, "think": self.think})

    def send(self, cmd: dict[str, Any]) -> None:
        self.todo.put(cmd)

    def command(self, word: str, rest: str) -> None:
        if self.busy and word not in ("/help", "/stats", "/quit", "/diff"):
            return self.on_notice({"message": f"{word} works when Volta is done. Esc stops it."})
        if word == "/quit":
            self.over = True
        elif word == "/help":
            for c, s in COMMANDS.items():
                self.put(Text.assemble((f"  {c:<9}", f"bold {BLUE}"), (s, "")))
            self.put(Text("  @ names a file · Tab completes · Esc stops · \\ and Enter starts a new line\n  Write while Volta works, and it reads that before its next step.\n", style="dim"))
        elif word == "/model":
            some = [m for m in self.volta.usable()]
            if rest:
                hit = some[int(rest) - 1] if rest.isdigit() and 0 < int(rest) <= len(some) else next((m for m in some if rest.lower() in m["name"].lower()), None)
                if not hit:
                    return self.on_error({"message": f"There is no model {rest}."})
                if not hit["fits"]:
                    return self.on_error({"message": f"{hit['name']} needs about {hit['need_mb'] / 1024:.0f} GB of free memory."})
                self.model = hit["name"]
            for i, m in enumerate(some, 1):
                here = m["name"] == (self.model or self.volta.model or self.best)
                self.put(Text(f"  {'●' if here else ' '} {i:>2}  {m['name']}  " + ("" if m["fits"] else "too big now  ") + ("sees pictures" if m["sees"] else ""), style=f"bold {BLUE}" if here else "" if m["fits"] else "dim"))
            self.put(Text(""))
        elif word == "/think":
            if rest:
                level = next((v for n, v in LEVELS.items() if rest.lower() in (n, v)), None)
                if not level:
                    return self.on_error({"message": "Choose still, ripple, wave or great wave."})
                self.think = level
            self.put(Text(f"  Thinks: {self.level()}" + ("  Only for hard problems, each step can take minutes." if self.think == "max" else "") + "\n", style="dim"))
        elif word in ("/ask", "/edit"):
            self.mode = word[1:]
            if word == "/ask":
                self.volta.agent.free["change"] = False
            self.put(Text(f"  {COMMANDS[word]}.\n", style="dim"))
        elif word == "/mcp":
            does, _, what = rest.partition(" ")
            if does in ("on", "off"):
                self.send({"op": "mcp", "do": "switch", "name": what, "on": does == "on"})
            elif does in ("add", "remove"):
                self.send({"op": "mcp", "do": does, "text": what, "name": what if does == "remove" else ""})
            else:
                self.volta.servers()
        elif word == "/context":
            name = self.model or self.volta.model or self.volta.best()
            rooms = next((m["rooms"] for m in self.volta.usable() if m["name"] == name), [])
            if rest:
                n = 0 if rest == "max" else next((r["size"] for r in rooms if rest.lower().rstrip("k") in (str(r["size"]), str(r["size"] // 1024))), None)
                if n is None:
                    return self.on_error({"message": "Choose one of the sizes that /context shows, or max."})
                self.volta.choose(n)
            want, best = self.volta.wish(), max((r["size"] for r in rooms if r["fits"]), default=0)
            for r in rooms:
                here = r["size"] == (want or best)
                self.put(Text(f"  {'●' if here else ' '} {r['size'] // 1024:>4}k  {r['size']:>7,} tokens · about {r['need_mb'] / 1024:.1f} GB" + ("" if r["fits"] else " · too big now"), style=f"bold {BLUE}" if here else "" if r["fits"] else "dim"))
            self.put(Text(f"  {name}: at most {best:,} tokens fit right now. /context max always takes that.\n  Counts from the next order on.\n", style="dim"))
        elif word == "/stats":
            t = self.total
            full = f" · context {t['full'][0]:,} of {t['full'][1]:,}" if t["full"] else ""
            self.put(Text(f"  {t['orders']} orders · {t['tokens']:,} tokens · {t['seconds']} s{full}\n", style="dim"))
        elif word == "/diff":
            r = subprocess.run(["git", "-C", str(self.volta.agent.root), "--no-pager", "diff", "HEAD", "--no-ext-diff", "--no-textconv"], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
            self.diff(r.stdout, 400) if r.stdout.strip() else self.put(Text("  Nothing changed since the last commit." if r.returncode == 0 else "  This folder has no commits yet.", style="dim"))
            self.put(Text(""))
        elif word == "/undo":
            a = self.volta.agent
            last = next((s["id"] for s in reversed(a.steps.values()) if s["kind"] == "change" and s["state"] == "ok"), "")
            if not last and rest != "all":
                return self.on_notice({"message": "There is no change to take back."})
            problem = a.undo_order(a.order) if rest == "all" else a.undo(last)
            self.on_error({"message": problem}) if problem else self.put(Text("  Taken back.\n", style="dim"))
        elif word == "/chats":
            some = self.volta.chats(self.volta.agent.root)
            if rest.isdigit() and 0 < int(rest) <= len(some):
                return self.send({"op": "open", "project": str(self.volta.agent.root), "chat": some[int(rest) - 1]["id"]})
            for i, c in enumerate(some[:15], 1):
                self.put(Text(f"  {i:>2}  {time.strftime('%d %b %H:%M', time.localtime(c['at']))}  {' '.join(c['title'].split())}", no_wrap=True, overflow="ellipsis"))
            self.put(Text("" if some else "  No earlier chats here.\n", style="dim"))
        elif word == "/clear":
            self.total = {"orders": 0, "tokens": 0, "seconds": 0, "full": None}
            self.send({"op": "open", "project": str(self.volta.agent.root), "new": True})
            self.put(Text("  A new chat.\n", style="dim"))
        elif word == "/update":
            self.send({"op": "update"})
        elif word == "/unload":
            self.send({"op": "unload"})
            self.put(Text("  The model leaves the memory.\n", style="dim"))

    # -- the part that stays below ----------------------------------------------------------
    def level(self) -> str:
        return next(n for n, v in LEVELS.items() if v == self.think).title().replace("Great", "The Great")

    def __rich__(self) -> Group:
        wide, rows = self.out.width, []
        if words := self.words.strip():
            rows = [Padding(x, (0, 2)) for x in list(Text(words).wrap(self.out, max(20, wide - 4)))[-max(4, self.out.height // 3):]] + [Text("")]
        if self.asked:
            rows.append(Text(self.asked["text"], style="bold"))
            rows += [Text(f"{'›' if i == self.pick and not self.line.text else ' '} {i + 1}  {label}", style=f"bold {BLUE}" if i == self.pick and not self.line.text else "") for i, (label, _) in enumerate(self.options())]
            if self.asked.get("open"):
                rows.append(Text("  or write your own answer", style="dim"))
        elif self.busy:
            spent = int(time.monotonic() - self.since)
            rate = f" · {self.rate:.0f} tok/s" if self.rate and self.phase.startswith(("Thinking", "Writing", "Preparing")) else ""
            rows.append(Text.assemble(("● ", BLUE if int(time.monotonic() * 2) % 2 else FOAM), (self.phase or "Working", "bold"), (f"  {spent} s{rate} · Esc stops", "dim"), no_wrap=True, overflow="ellipsis"))
            if self.tail:
                rows.append(Text(f"  └ {self.tail}", style="dim", no_wrap=True, overflow="ellipsis"))
        elif self.ideas and not self.line.text:
            rows += [Text(f"  {i}  {x}", style=FOAM, no_wrap=True, overflow="ellipsis") for i, x in enumerate(self.ideas, 1)]
        rough = 0.35 if self.phase.startswith("Loading") else 0.7 if self.phase.startswith(("Thinking", "Writing")) else 1.0
        rows.append(sea(wide, time.monotonic(), rough) if self.busy and not self.asked else Text("─" * wide, style=BLUE))
        t, a = self.line.text, self.line.at
        if t:
            here = a < len(t) and t[a] != "\n"
            typed = Text.assemble(t[:a], (t[a] if here else " ", "reverse"), t[a + here:])
        else:
            hint = "Press Ctrl+C again to leave" if time.monotonic() - self.again < 2 else "Your answer" if self.asked else "Add something while Volta works" if self.busy else "What should change?"
            typed = Text.assemble((" ", "reverse"), (hint, "dim"))
        lines = typed.wrap(self.out, max(10, wide - 3))
        rows += [Text.assemble(("› " if i == 0 else "  ", f"bold {BLUE}"), x) for i, x in enumerate(list(lines)[-8:])]
        rows.append(Text("─" * wide, style=BLUE))
        if hits := self.matches():
            rows += [Text.assemble((f"  {w:<10}", BLUE), (s, "dim"), no_wrap=True, overflow="ellipsis") for w, s in hits[:8]]
        else:
            full = self.total["full"]
            rows.append(Text("  " + " · ".join(x for x in (self.model or self.volta.model or self.best, self.level(), "changes files" if self.mode == "edit" else "asks first",
                                                         f"{(self.volta.size or self.volta.wish()) // 1024 or 'max'}k context".replace("maxk", "max") + (f", {100 * full[0] // full[1]} % used" if full else ""), "/help") if x), style="dim", no_wrap=True, overflow="ellipsis"))
        return Group(*rows)

    def greet(self, project: str) -> None:
        root = str(Path(project).expanduser().resolve()).replace(str(Path.home()), "~")
        lines = [Text.assemble((" Volta ", f"bold #0a1728 on {FOAM}"), (f"  Hokusai {__version__}", "dim")), Text(""),
                 Text(root if len(root) < 44 else "…" + root[-42:], style="bold"),
                 Text(""),
                 Text.assemble(("/help", BLUE), (" lists the commands", "dim")), Text.assemble(("@", BLUE), (" names a file", "dim"))]
        self.put(Text(""))
        for x in welcome(self.out.width, lines):
            self.put(Text(" ") + x if self.out.width > 112 else x)
        self.put(Text(""))

    def news(self) -> None:
        try:
            new = update.latest(self.volta.cfg)
        except (update.UpdateError, OSError):
            return
        if new["new"]:
            self.put(Text(f"  Hokusai {new['version']} is out. /update installs it.\n", style=FOAM))

    # -- running ----------------------------------------------------------------------------
    def work(self, keeper: Any) -> None:
        self.best = self.volta.best() or "no model fits, see /model"
        while (cmd := self.todo.get()) is not None:
            if keeper.skip(cmd):
                continue
            self.volta.stop.clear()
            self.busy = cmd["op"]
            self.now({"mcp": "Connecting", "unload": "Unloading"}.get(cmd["op"], "Working"))
            try:
                if cmd["op"] == "update":
                    self.now("Updating")
                    self.put(Text(f"  {update.install(lambda done, all: self.now(f'Downloading {100 * done // all} %'))}\n", style=GOOD))
                else:
                    with keeper.order(cmd["op"]):
                        self.volta.do(cmd)
            except (Refused, update.UpdateError) as exc:
                self.say("error", message=str(exc))
            except Exception as exc:  # noqa: BLE001 - one failed order must not end Volta
                self.say("error", message=f"{type(exc).__name__}: {str(exc)[:300]}")
            self.flush()
            self.busy, self.phase, self.asked, self.rate, self.tail = "", "", None, 0.0, ""

    def run(self, project: str, resume: bool) -> int:
        from atelier.euler import studio as base
        base.emit = self.say  # loading reports through the same function as in the app
        with Keys() as board:  # from the start, so that early keys do not stand in the picture
            return self.talk(project, resume, board)

    def talk(self, project: str, resume: bool, board: Keys) -> int:
        from atelier.keeper import Keeper
        self.greet(project)
        try:
            self.volta.open_project(project, new=not resume)
        except Refused as exc:
            self.put(Text(f"{exc}\nFor example: hokusai ~/my-project", style=BAD))
            return 1
        keeper = Keeper(self.volta, self.todo, self.say, self.volta.cfg).start()
        worker = threading.Thread(target=self.work, args=(keeper,), daemon=True)
        worker.start()
        threading.Thread(target=self.news, daemon=True).start()
        try:
            with Live(self, console=self.out, auto_refresh=False, transient=True) as live:
                while not self.over:
                    for name, text in board.read(0.1):
                        self.press(name, text)
                    live.refresh()  # here and not in a thread of rich, where an error would only stop the picture
        except (EOFError, KeyboardInterrupt):
            pass
        finally:
            self.volta.stop.set()
            self.todo.put(None)
            worker.join(15)
            keeper.stop()
            self.volta.close()
        return 0


def run(cfg: dict, project: str, model: str | None, mode: str, think: str, resume: bool = False) -> int:
    os.environ.setdefault("ATELIER_LANG", "en")
    return App(cfg, Console(highlight=False), model, mode, think).run(project, resume)
