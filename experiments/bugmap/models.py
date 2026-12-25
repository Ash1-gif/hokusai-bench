"""Small helper around the bench's llama-server: one model at a time, short questions, yes/no as a probability."""
import contextlib
import math
import time
from pathlib import Path

import httpx

from atelier import server
from atelier.config import load_config
from atelier.detect import gguf


class Model:
    def __init__(self, s):
        self.c = httpx.Client(base_url=s.base_url, headers={"Authorization": "Bearer " + s.api_key}, timeout=240)
        self.calls = self.tokens_in = self.tokens_out = 0
        self.seconds = 0.0

    def chat(self, messages, max_tokens, temperature=0.0, seed=1, **more) -> dict:
        t = time.time()
        r = self.c.post("/v1/chat/completions", json={"messages": messages, "max_tokens": max_tokens, "temperature": temperature, "seed": seed,
                                                      "chat_template_kwargs": {"enable_thinking": False}, **more})
        r.raise_for_status()
        d = r.json()
        self.calls += 1
        self.tokens_in += d["usage"]["prompt_tokens"]
        self.tokens_out += d["usage"]["completion_tokens"]
        self.seconds += time.time() - t
        return d["choices"][0]

    def ask(self, prompt, max_tokens, temperature=0.0, seed=1, **more) -> str:
        return (self.chat([{"role": "user", "content": prompt}], max_tokens, temperature, seed, **more)["message"]["content"] or "").strip()

    def choose(self, prompt, options: list[str]) -> dict[str, float]:
        """How likely each one-token option is as the first word of the answer."""
        top = self.chat([{"role": "user", "content": prompt}], 1, logprobs=True, top_logprobs=40)["logprobs"]["content"][0]["top_logprobs"]
        p = dict.fromkeys(options, 1e-9)
        for x in top:
            w = x["token"].strip().strip("*").lower()
            for o in options:
                if w == o.lower():
                    p[o] += math.exp(x["logprob"])
        total = sum(p.values())
        return {o: v / total for o, v in p.items()}


@contextlib.contextmanager
def serve(name: str, ctx: int, log_dir: Path):
    path = next(p for p in sorted((Path.home() / "llm-bench/models" / name).glob("*.gguf")) if "mmproj" not in p.name)
    binary = next((Path.home() / ".local/share/atelier/llama.cpp").glob("*/*/llama-server"))
    s = server.LlamaServer(str(binary), server.server_args(gguf.inspect(path), load_config(None), None, ctx, False), Path(log_dir) / f"{name}.log")
    s.start()
    try:
        yield Model(s)
    finally:
        s.stop()
