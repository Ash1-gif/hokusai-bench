"""Measured memory of local models: what llama-server really allocated the last time.

After each successful load the buffer sizes from llama-server's log (server.parse_memory) are kept
per model file. The next check before loading uses them instead of the rule of thumb. Models with an
n-gram table are left out: their need depends on the page cache, not on buffers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from atelier.config import data_dir

BUFFERS = ("model_gpu_mb", "model_cpu_mb", "compute_gpu_mb", "compute_cpu_mb")
PROCESS_MB = 768  # llama-server itself: tokenizer, chat template, request buffers


def _path() -> Path:
    return data_dir() / "memory.json"


def _load() -> dict[str, Any]:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _key(model: dict) -> str:
    return f"{Path(model['path']).name}|{model['file_size']}"


def record(model: dict, ctx: int, report: dict[str, Any] | None) -> None:
    """Store one measurement; a log without model or KV buffers is not one."""
    if not report or not ctx:
        return
    kv = report.get("kv_gpu_mb", 0) + report.get("kv_cpu_mb", 0)
    if kv and model.get("cpu_tensor_bytes"):  # its other buffers say nothing about the memory, the context does
        _path().write_text(json.dumps({**_load(), _key(model) + "|context": {"ctx": ctx, "kv_mb": round(kv, 1)}}, indent=1), encoding="utf-8")
        return
    if not (report.get("model_gpu_mb") or report.get("model_cpu_mb")) or not kv:
        return
    data = _load()
    data[_key(model)] = {"ctx": ctx, "kv_mb": round(kv, 1),
                         "fixed_mb": round(sum(report.get(k, 0) for k in BUFFERS), 1)}
    _path().write_text(json.dumps(data, indent=1), encoding="utf-8")


def context_mb(model: dict, tokens: int) -> float:
    """What so many more tokens of context cost: from an earlier load, else from the header of the file, else a careful guess of 64 KB each."""
    data = _load() if model.get("path") else {}
    m = data.get(_key(model) + "|context") or data.get(_key(model)) if data else None
    return tokens * (m["kv_mb"] / m["ctx"] if m else (model.get("context_bytes") or 0) / 2**20 or 1 / 16)


def measured_mb(model: dict, ctx: int) -> float | None:
    """Memory for this model at this context, or None without a measurement. A larger context than
    measured scales the KV cache linearly; a smaller one is not credited."""
    if model.get("cpu_tensor_bytes") or not model.get("path"):
        return None
    m = _load().get(_key(model))
    if not m:
        return None
    return m["fixed_mb"] + m["kv_mb"] * max(1.0, ctx / m["ctx"]) + PROCESS_MB
