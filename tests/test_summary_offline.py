import socket

import pytest

from atelier import offline, summary


def row(model, task, score, suite="B", status="ok", **kw):
    return {"model": model, "task_id": task, "task_version": 1, "suite": suite, "status": status,
            "score": score, "reasoning": "off", "device_profile_hash": "h", "total_s": 30, **kw}


def test_unsupported_is_not_zero():
    rows = [row("a", "x", 80), row("a", "v", None, status="unsupported"),
            row("a", "t", None, suite="A", decode_tps=30.0, case="tg128@d0", measured_by="llama-bench",
                reasoning=None)]
    s = summary.model_summary(rows, {"B": 1})
    assert s[0]["suite_scores"]["B"] == 80
    assert s[0]["unsupported"] == {"B": ["v"]}
    assert s[0]["decode_tps"] == 30.0
    assert s[0]["project_score"]["score"] == 80


def test_offline_blocks_remote_allows_local():
    offline.enable()
    try:
        with pytest.raises(OSError):
            socket.create_connection(("192.0.2.1", 80), timeout=1)
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        socket.create_connection(srv.getsockname(), timeout=1).close()
        srv.close()
        rep = offline.report()
        assert rep["blocked_attempts"] and rep["local_connections"] >= 1
    finally:
        offline.disable()
