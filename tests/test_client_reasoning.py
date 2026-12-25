"""reasoning="off" must work for templates that refuse reasoning_effort next to enable_thinking=false (Qwen4)."""

import json

import httpx
import pytest

from atelier.client import ChatClient, ChatError

OK = b'data: {"choices":[{"delta":{"content":"hi"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'


def client(handler):
    c = ChatClient("http://127.0.0.1:1")
    c.http = httpx.Client(transport=httpx.MockTransport(handler))
    return c


def test_conflicting_effort_is_dropped_and_remembered():
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body.get("reasoning_effort"))
        if "reasoning_effort" in body:
            return httpx.Response(500, json={"error": {"message": "Conflicting thinking settings: enable_thinking=false "
                                                                  "with reasoning_effort=low."}})
        return httpx.Response(200, content=OK)

    c = client(handler)
    assert c.chat([{"role": "user", "content": "x"}], reasoning="off").content == "hi"
    c.chat([{"role": "user", "content": "x"}], reasoning="off")
    assert seen == ["low", None, None]


def test_other_errors_are_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(500, text="out of memory")

    with pytest.raises(ChatError):
        client(handler).chat([{"role": "user", "content": "x"}], reasoning="off")
    assert len(calls) == 1
