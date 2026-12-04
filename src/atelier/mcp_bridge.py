"""Connect the built-in agent loop to the Atelier MCP server, so local models use the same tools as agents."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from atelier.agent_loop import LoopResult
from atelier.client import ChatClient, ChatError

NUDGE = ("Du hast noch nichts mit submit_work abgegeben. Zeichne dein Bild mit den Leinwand-Werkzeugen "
         "(z. B. draw_pixel_map) und rufe dann submit_work auf. Schreibe das Bild nicht als Text.")
MAX_NUDGES = 2
MAX_BROKEN_IN_ROW = 4
BROKEN_CALL = ("Dein letzter Werkzeug-Aufruf war unvollständig und wurde nicht ausgeführt (vermutlich zu lang). "
               "Zeichne in kleineren Schritten: Formen-Werkzeuge oder draw_pixels mit wenigen Pixeln.")


def _mark(workdir: Path, phase: str, turn: int) -> None:
    """Turn timing for the duel replay: when the model starts thinking and when its answer is back."""
    with (workdir / "turns.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": time.time(), "phase": phase, "turn": turn}) + "\n")


def _get(obj: Any, *names: str) -> Any:
    """Field access that works with mcp 1.x (camelCase) and 2.x (snake_case)."""
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    return None


def to_openai_tool(tool: Any) -> dict[str, Any]:
    schema = dict(_get(tool, "inputSchema", "input_schema") or {"type": "object", "properties": {}})
    schema.pop("title", None)
    return {"type": "function", "function": {"name": tool.name, "description": tool.description or "",
                                              "parameters": schema}}


def result_text(res: Any) -> str:
    """MCP tool result as text for the chat history (images are only noted)."""
    data = _get(res, "structuredContent", "structured_content")
    if data is not None:
        if isinstance(data, dict) and set(data) == {"result"}:
            data = data["result"]
        return json.dumps(data, ensure_ascii=False)
    parts = []
    for item in res.content or []:
        if getattr(item, "type", "") == "text":
            parts.append(item.text)
        elif getattr(item, "type", "") == "image":
            parts.append("[Bild-Vorschau erzeugt]")
    return "\n".join(parts) or "{}"


async def _run(client: ChatClient, messages: list[dict[str, Any]], allowed: list[str], workdir: Path,
               session_name: str, *, palette: str = "water", size: int = 16, max_steps: int, max_tokens: int,
               temperature: float, seed: int,
               reasoning: str, deadline: float) -> tuple[LoopResult, list[dict[str, Any]], list[str] | None]:
    params = StdioServerParameters(command=sys.executable,
                                   args=["-m", "atelier.canvas.mcp_server", "--workdir", str(workdir),
                                         "--session", session_name, "--palette", palette,
                                         "--size", str(size)])
    trace: list[dict[str, Any]] = []
    res = LoopResult(final=None)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = (await session.list_tools()).tools
            tools = [to_openai_tool(t) for t in listed if not allowed or t.name in allowed]
            msgs = list(messages)
            last_sig: tuple[str, str] | None = None
            repeats = 0
            broken_row = broken_total = 0
            for turn in range(1, max_steps + 1):
                if time.perf_counter() > deadline:
                    raise TimeoutError("Zeitlimit überschritten")
                _mark(workdir, "think", turn)
                try:
                    # After a broken turn the seed moves on, so the model does not repeat the same output.
                    comp = client.chat(msgs, tools=tools, max_tokens=max_tokens, temperature=temperature,
                                       seed=seed + broken_total, reasoning=reasoning, deadline=deadline)
                    broken_row = 0
                    _mark(workdir, "act", turn)
                except ChatError as exc:
                    _mark(workdir, "act", turn)
                    # The server could not parse the model's output (tool call cut off by max_tokens, or
                    # output outside the chat format). The turn counts as a broken call; the model is told.
                    text_exc = str(exc).lower()
                    if not any(w in text_exc for w in ("tool call", "parse", "format")):
                        raise
                    broken_row += 1
                    broken_total += 1
                    res.turns = turn
                    if broken_row >= MAX_BROKEN_IN_ROW:
                        trace.append({"turn": turn, "name": "(ungültiger Aufruf)", "raw_args": str(exc)[:300],
                                      "valid": False, "args_ok": False, "args": None,
                                      "result": {"error": "Abbruch nach mehreren unlesbaren Aufrufen"}})
                        res.stopped = "broken_calls"
                        break
                    trace.append({"turn": turn, "name": "(ungültiger Aufruf)", "raw_args": str(exc)[:300],
                                  "valid": False, "args_ok": False, "args": None,
                                  "result": {"error": "Werkzeug-Aufruf nicht lesbar"}})
                    msgs.append({"role": "user", "content": BROKEN_CALL})
                    continue
                res.turns = turn
                res.final = comp
                res.prompt_tokens += comp.prompt_tokens or 0
                res.output_tokens += comp.output_tokens or 0
                res.reasoning_text += comp.reasoning
                res.ttft_s = res.ttft_s if res.ttft_s is not None else comp.ttft_s
                if comp.decode_tps:
                    res.decode_tps.append(comp.decode_tps)
                if comp.prefill_tps:
                    res.prefill_tps.append(comp.prefill_tps)
                if not comp.tool_calls:
                    if res.nudges >= MAX_NUDGES:
                        break
                    # Same reminder for every model, counted and shown in the report.
                    res.nudges += 1
                    msgs.append(comp.message())
                    msgs.append({"role": "user", "content": NUDGE})
                    trace.append({"turn": turn, "name": "(Erinnerung)", "raw_args": "", "valid": True,
                                  "args_ok": True, "args": None, "result": {"text": NUDGE}})
                    continue
                res.turn_calls.append(comp.tool_calls)
                msgs.append(comp.message())
                submitted = False
                for call in comp.tool_calls:
                    name, raw = call["function"]["name"], call["function"]["arguments"]
                    entry: dict[str, Any] = {"turn": turn, "name": name, "raw_args": raw[:2000]}
                    try:
                        args = json.loads(raw or "{}")
                        if not isinstance(args, dict):
                            raise ValueError
                    except ValueError:
                        text = json.dumps({"error": "Ungültige Argumente: kein JSON-Objekt."})
                        entry.update(valid=False, args_ok=False, args=None, result={"error": "kein JSON"})
                    else:
                        sig = (name, json.dumps(args, sort_keys=True))
                        repeats = repeats + 1 if sig == last_sig else 0
                        last_sig = sig
                        if repeats >= 2:
                            # Third identical call in a row: not executed, same rule for every model.
                            text = json.dumps({"error": "Derselbe Aufruf zum dritten Mal hintereinander. Nutze ein "
                                               "anderes Werkzeug, zum Beispiel check() oder submit_work()."},
                                              ensure_ascii=False)
                            entry.update(valid=True, args_ok=False, args=args, result={"error": "Wiederholung"})
                        elif allowed and name not in allowed:
                            text = json.dumps({"error": f"Unbekanntes Werkzeug '{name}'."})
                            entry.update(valid=False, args_ok=False, args=args, result={"error": "unbekannt"})
                        else:
                            out = await session.call_tool(name, args)
                            text = result_text(out)
                            failed = bool(_get(out, "isError", "is_error")) or '"error"' in text[:200]
                            entry.update(valid=not _get(out, "isError", "is_error"), args_ok=not failed, args=args,
                                         result={"text": text[:300]})
                            submitted |= name == "submit_work" and not failed
                    trace.append(entry)
                    msgs.append({"role": "tool", "tool_call_id": call["id"], "content": text})
                if submitted:
                    break
            else:
                res.stopped = "max_steps"
            grid_res = await session.call_tool("get_pixel_map", {})
            try:
                grid = json.loads(result_text(grid_res))
            except ValueError:
                grid = None
    return res, trace, grid


def run_mcp_task(client: ChatClient, messages: list[dict[str, Any]], allowed: list[str], workdir: Path,
                 session_name: str, **kw: Any) -> tuple[LoopResult, list[dict[str, Any]], list[str] | None]:
    try:
        return asyncio.run(_run(client, messages, allowed, workdir, session_name, **kw))
    except BaseExceptionGroup as group:
        # anyio wraps errors from inside the MCP session; hand the first real one to the runner,
        # which records it as an error or timeout instead of ending the whole session.
        exc: BaseException = group
        while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
            exc = exc.exceptions[0]
        raise exc from None
