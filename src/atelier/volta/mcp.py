"""Tools of other programs over MCP, for Volta: programs on this PC (stdio) and servers with a web address.

The user adds them in the app or writes them into <data_dir>/volta/mcp.json, in the usual form:
    {"mcpServers": {"name": {"command": "…", "args": ["…"], "env": {"KEY": "…"}}, "other": {"url": "https://…", "headers": {"Authorization": "…"}}}}
Only this file counts. A project cannot bring its own servers, because they run outside the sandbox with all rights of the user.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import ipaddress
import json
import os
import re
import shlex
import shutil
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from atelier.mcp_bridge import result_text, to_openai_tool
from atelier.volta import tools as T

MOST = 24  # tools in all; every description costs context
START, CALL = 60, 600  # seconds
QUIET, DOUBT = 15, 60  # after this the display says that nothing came yet, and after that the user decides


def config(path: Path, all: bool = False) -> dict[str, dict[str, Any]]:
    """The servers in the file, with all=True also those switched off. Raises ToolError when the file is there but cannot be used."""
    if not path.is_file():
        return {}
    try:
        servers = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]
        return {str(k): v for k, v in servers.items() if isinstance(v, dict) and (all or not v.get("disabled"))}
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        raise T.ToolError(f"mcp.json cannot be read: {exc}") from None


def save(path: Path, servers: dict[str, Any], key: str = "mcpServers") -> None:
    """Write the servers, or the hooks. Other entries of the file stay. It can hold keys, so only the user may read it."""
    try:
        whole = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError) as exc:
        raise T.ToolError(f"{path.name} cannot be read: {exc}") from None
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump({**whole, key: servers}, f, ensure_ascii=False, indent=2)
    new.replace(path)


def parse(text: str, name: str = "", keys: str = "") -> dict[str, dict[str, Any]]:
    """What the user pasted: a command, a web address, or the JSON from a README."""
    text, name = text.strip(), name.strip()
    if not text:
        raise T.ToolError("Paste a command, a web address, or the JSON from a README.")
    pairs = {}
    for line in filter(None, map(str.strip, keys.splitlines())):
        m = re.fullmatch(r"([\w-]+)\s*[=:]\s*(.+)", line)
        if not m:
            raise T.ToolError("Write each key on its own line, like NAME=value.")
        pairs[m[1]] = m[2]
    if text[0] in '{"':
        try:
            data = json.loads(text)
        except ValueError:
            try:
                data = json.loads("{" + text.rstrip(", \n") + "}")
            except ValueError as exc:
                raise T.ToolError(f"This JSON is not complete: {exc}") from None
        if not isinstance(data, dict):
            raise T.ToolError("This JSON holds no server.")
        found = data.get("mcpServers") or data.get("servers") or data
        if isinstance(found, dict) and ("command" in found or "url" in found):
            found = {name: found}
        out = {str(k): dict(v) for k, v in found.items() if isinstance(v, dict) and (v.get("command") or v.get("url"))} if isinstance(found, dict) else {}
        if not out:
            raise T.ToolError("This JSON holds no server with a command or a web address.")
        if name and len(out) == 1:
            out = {name: next(iter(out.values()))}
    elif re.match(r"https?://", text):
        out = {name or (urlsplit(text).hostname or "web").removeprefix("www.").removeprefix("mcp.").split(".")[0]: {"url": text}}
    else:
        try:
            words = shlex.split(text.replace("\\", "\\\\") if sys.platform == "win32" else text)
        except ValueError as exc:
            raise T.ToolError(f"This command is not complete: {exc}") from None
        env = {}
        while words and (m := re.fullmatch(r"([A-Za-z_]\w*)=(.*)", words[0])):
            env[m[1]] = m[2]
            words.pop(0)
        if not words:
            raise T.ToolError("The command is missing.")
        package = next((w for w in words[1:] if not w.startswith("-") and w not in ("run", "exec", "dlx")), words[0])
        guess = re.split(r"[/\\]", package)[-1].split("@")[0]
        out = {name or re.sub(r"^(?:mcp-)?(?:server-)?|(?:-mcp)?(?:-server)?(?:\.\w+)?$", "", guess) or guess: {"command": words[0], "args": words[1:], **({"env": env} if env else {})}}
    for n, s in out.items():
        if not re.fullmatch(r"[\w .-]{1,40}", n):
            raise T.ToolError("Give it a short name with letters and numbers." if not n else f"The name {n[:60]} does not work. Use letters and numbers.")
        if pairs:
            field = "env" if s.get("command") else "headers"
            s[field] = {**(s.get(field) or {}), **pairs}
        if not s.get("command"):
            safe(str(s["url"]))
    return out


def safe(url: str) -> None:
    """Keys must not cross the internet unprotected. Plain http is fine at home."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise T.ToolError("This web address does not work.")
    if parts.scheme == "http" and parts.hostname != "localhost":
        try:
            if not ipaddress.ip_address(parts.hostname).is_global:
                return
        except ValueError:
            pass
        raise T.ToolError("This address needs https. Plain http works only for your own network.")


def program(command: str) -> str:
    """Where a program is. An app from the menu does not know all folders the terminal knows."""
    home = Path.home()
    more = [home / ".local/bin", home / ".cargo/bin", home / ".bun/bin", home / ".volta/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin"), *sorted((home / ".nvm/versions/node").glob("*/bin"), reverse=True)]
    paths = os.pathsep.join([os.environ.get("PATH", ""), *map(str, more)])
    found = shutil.which(command, path=paths)
    if not found:
        need = {"npx": " It comes with Node.js.", "uvx": " It comes with uv.", "docker": " It comes with Docker."}.get(command, "")
        raise T.ToolError(f"{command} was not found on this PC.{need}")
    return found


SECRET = re.compile(r"key|token|secret|passw|auth|bearer|credential", re.I)


def places() -> dict[str, Path]:
    """Where other programs keep their MCP servers."""
    home = Path.home()
    desk = {"win32": Path(os.environ.get("APPDATA") or home / "AppData/Roaming"), "darwin": home / "Library/Application Support"}.get(sys.platform, home / ".config")
    return {"Claude Code": home / ".claude.json", "Claude Desktop": desk / "Claude/claude_desktop_config.json", "Cursor": home / ".cursor/mcp.json",
            "LM Studio": home / ".lmstudio/mcp.json", "VS Code": desk / "Code/User/mcp.json"}


def found(have: dict[str, Any]) -> list[dict[str, Any]]:
    """Servers other programs already use, to offer them. Keys are never taken along, only their names. Nothing starts by itself."""
    out: dict[str, dict[str, Any]] = {}
    for program_, path in places().items():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            servers = data.get("mcpServers") or (data.get("servers") if program_ == "VS Code" else None) or {}
            for name, s in servers.items():
                if name in have or name in out or not isinstance(s, dict) or not (s.get("command") or s.get("url")):
                    continue
                args, url = [str(a) for a in s.get("args") or []], urlsplit(str(s.get("url") or ""))
                bare = {"command": str(s["command"]), "args": args} if s.get("command") else {"url": f"{url.scheme}://{url.hostname}{f':{url.port}' if url.port else ''}{url.path}", **({"type": "sse"} if s.get("type") == "sse" else {})}
                if any(SECRET.search(a) for a in args) or url.query or url.username:
                    continue  # a key may be inside the command or the address itself
                out[name] = {"name": name, "from": program_, "text": json.dumps(bare, ensure_ascii=False), "shown": shlex.join([bare["command"], *args]) if s.get("command") else bare["url"],
                             "needs": sorted({**(s.get("env") or {}), **(s.get("headers") or {})})}
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return list(out.values())[:30]


def plain(res: Any) -> str:
    """The result as text. A result that is only one string stays readable, without quotes and \\n."""
    data = getattr(res, "structuredContent", None) or getattr(res, "structured_content", None)
    if isinstance(data, dict) and set(data) == {"result"} and isinstance(data["result"], str):
        return data["result"] or "(empty)"
    return result_text(res).replace("[Bild-Vorschau erzeugt]", "").strip() or "done"


def pictures(res: Any) -> list[str]:
    return [i.data for i in getattr(res, "content", None) or [] if getattr(i, "type", "") == "image" and isinstance(getattr(i, "data", None), str)]


@asynccontextmanager
async def connect(s: dict[str, Any], log: Any):
    """The two streams to a server, whichever kind it is."""
    if s.get("command"):
        from mcp import StdioServerParameters
        from mcp.client.stdio import get_default_environment, stdio_client
        found = program(str(s["command"]))
        env = {**get_default_environment(), **{k: str(v) for k, v in (s.get("env") or {}).items()}}
        env["PATH"] = os.pathsep.join(filter(None, [env.get("PATH", ""), str(Path(found).parent)]))  # npx needs node beside it
        async with stdio_client(StdioServerParameters(command=found, args=[str(a) for a in s.get("args") or []], env=env), errlog=log) as (read, write):
            yield read, write
        return
    url, headers = str(s.get("url") or ""), {k: str(v) for k, v in (s.get("headers") or {}).items()}
    safe(url)
    if s.get("type") == "sse" or urlsplit(url).path.rstrip("/").endswith("/sse"):
        from mcp.client.sse import sse_client
        async with sse_client(url, headers=headers) as streams:
            yield streams[0], streams[1]
        return
    from mcp.client import streamable_http as web
    if hasattr(web, "streamable_http_client"):
        async with web.create_mcp_http_client(headers=headers) as client, web.streamable_http_client(url, http_client=client) as streams:
            yield streams[0], streams[1]
    else:  # older versions of the package
        async with web.streamablehttp_client(url, headers=headers) as streams:
            yield streams[0], streams[1]


class Servers:
    def __init__(self, path: Path, notice: Callable[[str], None] = lambda t: None):
        self.path, self.notice = path, notice
        self.tools: list[dict[str, Any]] = []
        self.where: dict[str, tuple[str, str]] = {}  # name for the model: (server, name there)
        self.sessions: dict[str, Any] = {}
        self.seen: str | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.running: list[Any] = []
        self.state: dict[str, dict[str, Any]] = {}  # name: {state: ok | bad, say, tools}

    def shown(self) -> list[dict[str, Any]]:
        """All servers for the display. Names of keys, never their values."""
        out = []
        for name, s in config(self.path, all=True).items():
            url = urlsplit(str(s.get("url") or ""))
            now = {"state": "off"} if s.get("disabled") else self.state.get(name, {"state": "idle"})
            out.append({"name": name, "web": not s.get("command"), "where": Path(str(s["command"])).name if s.get("command") else url.hostname or "",
                        "keys": sorted({**(s.get("env") or {}), **(s.get("headers") or {})}), "say": "", "tools": [], **now})
        return out

    def add(self, text: str, name: str = "", keys: str = "") -> None:
        new, have = parse(text, name, keys), config(self.path, all=True)
        if twice := next((n for n in new if n in have), None):
            raise T.ToolError(f"There is already a server named {twice}. Choose another name, or remove the old one first.")
        save(self.path, {**have, **new})

    def switch(self, name: str, on: bool) -> None:
        have = config(self.path, all=True)
        if name in have:
            have[name] = {k: v for k, v in have[name].items() if k != "disabled"} | ({} if on else {"disabled": True})
            save(self.path, have)

    def remove(self, name: str) -> None:
        save(self.path, {k: v for k, v in config(self.path, all=True).items() if k != name})

    def web(self, name: str) -> bool:
        return not config(self.path, all=True).get(name, {}).get("command")

    def start(self) -> None:
        """Start the servers. Again only when the file changed."""
        now = self.path.read_text(encoding="utf-8", errors="replace") if self.path.is_file() else ""
        if now == self.seen:
            return
        self.close()
        self.seen = now
        try:
            servers = config(self.path)
        except T.ToolError as exc:
            return self.notice(str(exc))
        if not servers:
            return
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        waiting = []
        for name, s in servers.items():
            ready: concurrent.futures.Future = concurrent.futures.Future()
            self.running.append(asyncio.run_coroutine_threadsafe(self.hold(name, s, ready), self.loop))
            waiting.append((name, ready))
        for name, ready in waiting:
            try:
                self.offer(name, ready.result(START))
            except Exception as exc:  # noqa: BLE001 - one broken server must not stop Volta
                why = str(exc)[:200] or ("no answer" if isinstance(exc, concurrent.futures.TimeoutError) else type(exc).__name__)
                self.state[name] = {"state": "bad", "say": why}
                self.notice(f"The MCP server {name} did not start: {why}")

    async def hold(self, name: str, s: dict[str, Any], ready: concurrent.futures.Future) -> None:
        """One server from start to end, all in one task."""
        from mcp import ClientSession
        try:
            with (self.path.parent / "mcp.log").open("a", encoding="utf-8") as log:
                async with connect(s, log) as (read, write), ClientSession(read, write) as session:
                    await session.initialize()
                    listed = (await session.list_tools()).tools
                    self.sessions[name] = session
                    ready.set_result(listed)
                    await asyncio.Event().wait()  # until close() cancels this task
        except Exception as exc:  # noqa: BLE001
            while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
                exc = exc.exceptions[0]
            if not ready.done():
                ready.set_exception(T.ToolError(str(exc) or type(exc).__name__))
        finally:
            self.sessions.pop(name, None)

    def offer(self, server: str, listed: list[Any]) -> None:
        self.state[server] = {"state": "ok", "tools": [{"name": t.name, "about": (t.description or "").strip().split("\n")[0][:140]} for t in listed]}
        for tool in listed:
            if len(self.tools) >= MOST:
                return self.notice(f"Volta uses only the first {MOST} MCP tools. More would fill the memory of the model.")
            t = to_openai_tool(tool)
            name = re.sub(r"[^\w-]", "_", f"{server}__{tool.name}")[:64]
            if name in self.where or name in T.NAMES:
                continue
            t["function"]["name"], t["function"]["description"] = name, t["function"]["description"][:400]
            self.where[name] = (server, tool.name)
            self.tools.append(t)

    def call(self, name: str, args: dict[str, Any], stopped: Callable[[], bool], quiet: Callable[[int], None] = lambda s: None,
             patient: Callable[[Callable[[], bool]], bool] = lambda done: True) -> tuple[bool, str]:
        """quiet hears once a second how long nothing came. patient asks the user whether to wait on; its argument tells it that the answer came."""
        server, tool = self.where[name]
        self.pictures = []  # what this call returns beside its text
        session = self.sessions.get(server)
        if session is None or self.loop is None:
            raise T.ToolError(f"the MCP server {server} is not running")
        going = asyncio.run_coroutine_threadsafe(session.call_tool(tool, args), self.loop)
        t0, told, asked = time.monotonic(), 0, False

        def came() -> bool:
            """Whether the answer is there. Tells the time on the way, also while the question is open."""
            nonlocal told
            if (now := int(time.monotonic() - t0)) != told and now >= QUIET and not going.done():
                told = now
                quiet(now)
            return going.done()
        while (waited := time.monotonic() - t0) < CALL:
            try:
                res = going.result(0.2)
                break
            except concurrent.futures.TimeoutError as exc:
                if going.done():  # the tool itself ran out of time
                    return False, str(exc)[:500] or "the tool ran out of time"
                if stopped():
                    going.cancel()
                    return False, "stopped by the user"
                came()
                if waited >= DOUBT and not asked:
                    asked = True
                    if not patient(came) and not going.done():
                        going.cancel()
                        return False, "stopped by the user" if stopped() else f"no answer after {time.monotonic() - t0:.0f} seconds, the user did not want to wait longer. {server} may still be working on it. Do not call it again by yourself"
            except Exception as exc:  # noqa: BLE001 - whatever the other program raises
                return False, str(exc)[:500] or type(exc).__name__
        else:
            going.cancel()
            return False, f"no answer after {CALL} seconds"
        bad = getattr(res, "isError", None) or getattr(res, "is_error", None)
        text, self.pictures = plain(res), pictures(res)
        return not bad and not re.match(r"\W*error\b", text, re.I), text  # some servers only write that it failed

    def close(self) -> None:
        for r in self.running:
            r.cancel()
        if self.loop:
            async def rest() -> None:
                others = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
                await asyncio.wait(others, timeout=5) if others else None
            try:
                asyncio.run_coroutine_threadsafe(rest(), self.loop).result(8)
            except Exception:  # noqa: BLE001 - it ends with this process at the latest
                pass
            self.loop.call_soon_threadsafe(self.loop.stop)
        self.loop, self.running, self.tools, self.where, self.sessions, self.seen, self.state = None, [], [], {}, {}, None, {}
