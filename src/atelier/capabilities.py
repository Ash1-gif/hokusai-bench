"""Check what a model can really do, with tiny test requests (< 2000 tokens per model)."""

from __future__ import annotations

import json
import time
from typing import Any

import jsonschema

from atelier.client import ChatClient, ChatError
from atelier.config import data_dir
from atelier.tasks.builders import image_message, red_square_png

PROBE_VERSION = 2

WEATHER = {"type": "function", "function": {
    "name": "get_weather", "description": "Aktuelles Wetter für eine Stadt",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}
TIME = {"type": "function", "function": {
    "name": "get_time", "description": "Aktuelle Uhrzeit in einer Stadt",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}
SMALL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["name", "level"],
                "properties": {"name": {"type": "string"}, "level": {"type": "integer"}}}


def _args(call: dict) -> dict:
    try:
        return json.loads(call["function"]["arguments"] or "{}")
    except (json.JSONDecodeError, KeyError, TypeError):
        return {}


def probe(client: ChatClient, vision_possible: bool, seed: int = 42) -> dict[str, Any]:
    caps: dict[str, Any] = {"probe_version": PROBE_VERSION}
    tokens = 0
    t0 = time.perf_counter()

    def ask(*args, **kwargs):
        nonlocal tokens
        kwargs.setdefault("temperature", 0.0)
        kwargs.setdefault("seed", seed)
        res = client.chat(*args, **kwargs)
        tokens += (res.prompt_tokens or 0) + (res.output_tokens or 0)
        return res

    # Reasoning: default request, then try to switch it off.
    try:
        on = ask([{"role": "user", "content": "Was ist 12+30? Antworte nur mit der Zahl."}],
                 max_tokens=300, reasoning="default")
        off = ask([{"role": "user", "content": "Was ist 12+30? Antworte nur mit der Zahl."}],
                  max_tokens=300, reasoning="off")
        caps["reasoning"] = bool(on.reasoning.strip()) or "<think>" in on.content
        caps["reasoning_switchable"] = caps["reasoning"] and not off.reasoning.strip() and "<think>" not in off.content
        caps["metrics"] = on.timings_source
    except (ChatError, TimeoutError, OSError) as exc:
        caps["reasoning"] = None
        caps["error"] = f"Grundanfrage fehlgeschlagen: {exc}"[:200]
        return caps
    mode = "off" if caps["reasoning_switchable"] else "default"

    try:
        r = ask([{"role": "user", "content": "Wie ist das Wetter in Berlin?"}], tools=[WEATHER],
                max_tokens=300, reasoning=mode)
        calls = [c for c in r.tool_calls if c["function"]["name"] == "get_weather"]
        caps["tools"] = bool(calls) and "berlin" in str(_args(calls[0]).get("city", "")).lower()
    except (ChatError, TimeoutError) as exc:
        caps["tools"] = False
        caps["tools_error"] = str(exc)[:160]

    if caps["tools"]:
        try:
            r = ask([{"role": "user", "content": "Wie ist das Wetter in Berlin und wie spät ist es in Tokio?"}],
                    tools=[WEATHER, TIME], max_tokens=400, reasoning=mode)
            names = {c["function"]["name"] for c in r.tool_calls}
            caps["parallel_tools"] = {"get_weather", "get_time"} <= names
        except (ChatError, TimeoutError):
            caps["parallel_tools"] = False
    else:
        caps["parallel_tools"] = False

    try:
        r = ask([{"role": "user", "content": "Erfinde einen Helden. Felder: name (Text), level (Zahl)."}],
                max_tokens=200, reasoning=mode,
                response_format={"type": "json_schema",
                                 "json_schema": {"name": "held", "schema": SMALL_SCHEMA, "strict": True}})
        jsonschema.validate(json.loads(r.content), SMALL_SCHEMA)
        caps["json_schema"] = True
    except (ChatError, TimeoutError, ValueError, jsonschema.ValidationError):
        caps["json_schema"] = False

    caps["vision"] = False
    if vision_possible:
        try:
            r = ask([image_message("Welche Farbe hat das Quadrat? Antworte mit einem Wort.", red_square_png())],
                    max_tokens=200, reasoning=mode)
            caps["vision"] = any(w in r.content.lower() for w in ("rot", "red"))
        except (ChatError, TimeoutError):
            caps["vision"] = False

    props = client.props() or {}
    caps["context_server"] = (props.get("default_generation_settings") or {}).get("n_ctx")
    caps["probe_tokens"] = tokens
    caps["probe_seconds"] = round(time.perf_counter() - t0, 1)
    return caps


def apply_overrides(caps: dict[str, Any], cfg: dict, model_name: str) -> dict[str, Any]:
    over = cfg.get("models", {}).get(model_name, {}).get("capabilities", {})
    if over:
        caps = {**caps, **over, "overridden": sorted(over)}
    return caps


class CapabilityCache:
    """Probe results per model file and llama.cpp version, so later runs start faster."""

    def __init__(self) -> None:
        self.path = data_dir() / "capabilities.json"
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str) -> dict[str, Any] | None:
        caps = self.data.get(key)
        if caps and caps.get("probe_version") == PROBE_VERSION:
            return caps
        return None

    def put(self, key: str, caps: dict[str, Any]) -> None:
        if caps.get("error"):
            return
        self.data[key] = caps
        self.path.write_text(json.dumps(self.data, indent=1), encoding="utf-8")


def needs_met(needs: list[str], caps: dict[str, Any], ctx: int | None) -> tuple[bool, str]:
    for need in needs:
        if need.startswith("ctx:"):
            want = int(need[4:])
            if not ctx or ctx < want:
                return False, f"Kontext {ctx or '?'} < {want}"
        elif not caps.get(need):
            return False, f"Fähigkeit '{need}' fehlt"
    return True, ""
