"""Tools of other programs over MCP (stdio), for Volta.

The user writes them into <data_dir>/volta/mcp.json, in the usual form:
    {"mcpServers": {"name": {"command": "…", "args": ["…"], "env": {"KEY": "…"}}}}
Only this file counts. A project cannot bring its own servers, because they run outside the sandbox with all rights of the user.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import re
import threading
from pathlib import Path
from typing import Any, Callable

from atelier.mcp_bridge import result_text, to_openai_tool
from atelier.volta import tools as T

MOST = 24  # tools in all; every description costs context
START, CALL = 40, 180  # seconds


def config(path: Path) -> dict[str, dict[str, Any]]:
    """The servers in the file. Raises ToolError when the file is there but cannot be used."""
    if not path.is_file():
        return {}
    try:
        servers = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]
        return {str(k): v for k, v in servers.items() if isinstance(v, dict) and not v.get("disabled")}
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        raise T.ToolError(f"mcp.json cannot be read: {exc}") from None


class Servers:
    def __init__(self, path: Path, notice: Callable[[str], None] = lambda t: None):
        self.path, self.notice = path, notice
        self.tools: list[dict[str, Any]] = []
        self.where: dict[str, tuple[str, str]] = {}  # name for the model: (server, name there)
        self.sessions: dict[str, Any] = {}
        self.seen: str | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.running: list[Any] = []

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
                self.notice(f"The MCP server {name} did not start: {str(exc)[:200] or type(exc).__name__}")

    async def hold(self, name: str, s: dict[str, Any], ready: concurrent.futures.Future) -> None:
        """One server from start to end, all in one task."""
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        try:
            if not s.get("command"):
                raise T.ToolError("only servers with a command work, not those with a web address")
            params = StdioServerParameters(command=str(s["command"]), args=[str(a) for a in s.get("args") or []], env={k: str(v) for k, v in (s.get("env") or {}).items()} or None)
            with (self.path.parent / "mcp.log").open("a", encoding="utf-8") as log:
                async with stdio_client(params, errlog=log) as (read, write), ClientSession(read, write) as session:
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

    def call(self, name: str, args: dict[str, Any], stopped: Callable[[], bool]) -> tuple[bool, str]:
        server, tool = self.where[name]
        session = self.sessions.get(server)
        if session is None or self.loop is None:
            raise T.ToolError(f"the MCP server {server} is not running")
        going = asyncio.run_coroutine_threadsafe(session.call_tool(tool, args), self.loop)
        for _ in range(CALL * 5):
            try:
                res = going.result(0.2)
                break
            except concurrent.futures.TimeoutError:
                if stopped():
                    going.cancel()
                    return False, "stopped by the user"
            except Exception as exc:  # noqa: BLE001 - whatever the other program raises
                return False, str(exc)[:500] or type(exc).__name__
        else:
            going.cancel()
            return False, f"no answer after {CALL} seconds"
        bad = getattr(res, "isError", None) or getattr(res, "is_error", None)
        return not bad, result_text(res)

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
        self.loop, self.running, self.tools, self.where, self.sessions, self.seen = None, [], [], {}, {}, None
