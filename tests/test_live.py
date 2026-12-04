from pathlib import Path

import pytest

from atelier import live


def test_parse_link():
    assert live.parse_link("https://bench.example.org/j/AbC_123-xyz") == ("https://bench.example.org", "AbC_123-xyz")
    assert live.parse_link("http://127.0.0.1:8765/j/abcdefgh/") == ("http://127.0.0.1:8765", "abcdefgh")
    for bad in ("bench.example.org/j/abc", "https://x.org/admin", "http://x.org/j/abcdefgh", "ftp://x/j/abcdefgh"):
        with pytest.raises(live.LiveError):
            live.parse_link(bad)


def test_clean_removes_paths_and_secrets(monkeypatch):
    monkeypatch.setattr(live, "_WORDS", [(str(Path.home()), "~"), ("alice", "user"), ("alice-pc", "host")])
    row = {
        "path": "/home/alice/llm-bench/models/qwen/Qwen3-Q4_K_M.gguf",
        "mmproj": "C:\\Users\\alice\\models\\mmproj-F16.gguf",
        "error": "file not found: /home/alice/x/y.gguf",
        "note": "ran on alice-pc",
        "api_key": "sk-secret",
        "prompt_tokens": 12,
        "base_url": "http://127.0.0.1:11434",
        "nested": [{"server": "/opt/llama/llama-server"}],
    }
    out = live.clean(row)
    assert out["path"] == "Qwen3-Q4_K_M.gguf"
    assert out["mmproj"] == "mmproj-F16.gguf"
    assert "/home" not in out["error"] and out["error"].endswith("y.gguf")
    assert "alice" not in str(out)
    assert "api_key" not in out and out["prompt_tokens"] == 12
    assert out["base_url"] == "http://127.0.0.1:11434"
    assert out["nested"][0]["server"] == "llama-server"


def test_inactive_without_link(monkeypatch, tmp_path):
    monkeypatch.setattr(live, "config_path", lambda: tmp_path / "live.json")
    live._LINK.reset()
    assert not live.active()
    live.send("state", None, phase="x")  # no thread, no error
    assert live._LINK.thread is None
