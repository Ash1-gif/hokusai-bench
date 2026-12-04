"""The built-in agent loop for local models: call tools until the model answers without tools."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from atelier.client import ChatClient, Completion


@dataclass
class LoopResult:
    final: Completion | None
    turns: int = 0
    turn_calls: list[list[dict[str, Any]]] = field(default_factory=list)
    prompt_tokens: int = 0
    output_tokens: int = 0
    reasoning_text: str = ""
    ttft_s: float | None = None
    decode_tps: list[float] = field(default_factory=list)
    prefill_tps: list[float] = field(default_factory=list)
    stopped: str | None = None  # "max_steps" if the loop was cut off
    nudges: int = 0  # reminders sent because the model stopped without submit_work (MCP tasks)


def run_loop(client: ChatClient, messages: list[dict[str, Any]], tools: list[dict[str, Any]],
             execute: Callable[[int, str, str], dict[str, Any]], *, max_steps: int, max_tokens: int,
             temperature: float, seed: int, reasoning: str, deadline: float) -> LoopResult:
    msgs = list(messages)
    res = LoopResult(final=None)
    for turn in range(1, max_steps + 1):
        if time.perf_counter() > deadline:
            raise TimeoutError("Zeitlimit überschritten")
        comp = client.chat(msgs, tools=tools, max_tokens=max_tokens, temperature=temperature,
                           seed=seed, reasoning=reasoning, deadline=deadline)
        res.turns = turn
        res.prompt_tokens += comp.prompt_tokens or 0
        res.output_tokens += comp.output_tokens or 0
        res.reasoning_text += comp.reasoning
        if res.ttft_s is None:
            res.ttft_s = comp.ttft_s
        if comp.decode_tps:
            res.decode_tps.append(comp.decode_tps)
        if comp.prefill_tps:
            res.prefill_tps.append(comp.prefill_tps)
        res.final = comp
        if not comp.tool_calls:
            return res
        res.turn_calls.append(comp.tool_calls)
        msgs.append(comp.message())
        for call in comp.tool_calls:
            out = execute(turn, call["function"]["name"], call["function"]["arguments"])
            msgs.append({"role": "tool", "tool_call_id": call["id"],
                         "content": json.dumps(out, ensure_ascii=False)})
    res.stopped = "max_steps"
    return res
