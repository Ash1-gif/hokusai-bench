"""Quantization comparison: how much does a smaller version of the same model lose?

Measured with llama-perplexity on a fixed public-domain German text (Franz Kafka, "Die Verwandlung",
1915, from German Wikisource). The most precise version of a model on this PC is the reference: its
token probabilities are stored once (--kl-divergence-base), every other version is compared with
them. Reported per version:
- KLD: mean KL divergence from the reference (0 = identical; lower is better),
- same top token: share of positions where both pick the same most likely next token,
- PPL: perplexity on the text (lower is better; only comparable within the same model family).

Versions belong together when architecture, parameter count and the model's base name match.
All versions run with the same GPU settings: the backend alone shifts PPL slightly.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from importlib import resources
from pathlib import Path
from typing import Any

TEXT_FILE = "quant_text_de.txt"
CTX = 512
# Above this the text is foreign to the model: some chat-tuned models (gemma4, gpt-oss) only predict well
# inside their chat format and reach 300 to 30000 on raw text while they solve tasks normally.
PPL_PLAUSIBLE_MAX = 200.0
CHUNKS = 10

# Higher = more precise. Unknown quants rank lowest and are never the reference unless alone.
QUANT_ORDER = ["F32", "BF16", "F16", "Q8_0", "Q8_K_XL", "Q6_K_XL", "Q6_K", "Q5_K_XL", "Q5_K_M", "Q5_K_S", "Q5_1",
               "Q5_0", "Q4_K_XL", "IQ4_NL", "Q4_K_M", "Q4_K_S", "Q4_1", "IQ4_XS", "Q4_0", "Q3_K_XL", "Q3_K_L",
               "Q3_K_M", "IQ3_M", "Q3_K_S", "IQ3_S", "IQ3_XS", "IQ3_XXS", "Q2_K_XL", "Q2_K", "IQ2_M", "IQ2_S",
               "IQ2_XS", "IQ2_XXS", "IQ1_M", "IQ1_S"]


def text_path() -> Path:
    return Path(str(resources.files("atelier").joinpath("data", TEXT_FILE)))


def text_hash() -> str:
    return hashlib.sha256(text_path().read_bytes()).hexdigest()[:12]


def precision_rank(quant: str | None) -> int:
    q = (quant or "").upper().replace("-", "_")
    q = q.replace("UD_", "")
    return len(QUANT_ORDER) - QUANT_ORDER.index(q) if q in QUANT_ORDER else 0


def _base_name(gguf: dict[str, Any]) -> str:
    """Model name without quant and file decorations: 'Qwen3-4B-Q4_K_M' -> 'qwen3-4b'."""
    name = str(gguf.get("base_name") or gguf.get("name") or "")
    name = name.lower()
    q = str(gguf.get("quant") or "").lower()
    if q:
        name = name.replace(q.replace("_", "-"), "").replace(q, "")
    name = re.sub(r"[-_.](gguf|ud|imatrix|i1)\b", "", name)
    return re.sub(r"[-_.]+$", "", name)


def group_key(gguf: dict[str, Any]) -> str | None:
    """Versions of one model share architecture, exact parameter count and base name."""
    if not gguf.get("architecture") or not gguf.get("params"):
        return None
    return f"{gguf['architecture']}|{gguf['params']}|{_base_name(gguf)}"


def groups(ggufs: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """group key -> versions, most precise first (that one is the reference)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for g in ggufs:
        key = group_key(g)
        if key:
            out.setdefault(key, []).append(g)
    for members in out.values():
        members.sort(key=lambda g: (-precision_rank(g.get("quant")), -(g.get("file_size") or 0)))
    return out


NUM = r"(-?[\d.]+)"
PATTERNS = {
    "ppl": re.compile(r"Final estimate: PPL = " + NUM + r" \+/- " + NUM),
    "ppl_q": re.compile(r"Mean PPL\(Q\)\s*:\s*" + NUM + r"\s*±\s*" + NUM),
    "ppl_base": re.compile(r"Mean PPL\(base\)\s*:\s*" + NUM + r"\s*±\s*" + NUM),
    "kld": re.compile(r"Mean\s+KLD:\s*" + NUM + r"\s*±\s*" + NUM),
    "kld_99": re.compile(r"99\.0%\s+KLD:\s*" + NUM),
    "same_top": re.compile(r"Same top p:\s*" + NUM + r"\s*±\s*" + NUM),
}


def parse(output: str) -> dict[str, Any]:
    res: dict[str, Any] = {}
    for key, pat in PATTERNS.items():
        m = pat.search(output)
        if m:
            res[key] = float(m.group(1))
            if m.lastindex and m.lastindex > 1:
                res[key + "_err"] = float(m.group(2))
    if "ppl" not in res and "ppl_q" in res:
        res["ppl"], res["ppl_err"] = res["ppl_q"], res.get("ppl_q_err")
    if "kld" in res:
        res["kld"] = max(0.0, res["kld"])  # tiny negative values are float noise
    if "ppl" in res:
        res["ppl_reliable"] = res["ppl"] <= PPL_PLAUSIBLE_MAX
    return res


def perplexity_binary(llama: dict[str, Any]) -> str | None:
    """llama-perplexity next to llama-server / llama-bench of the same build."""
    for key in ("server", "bench"):
        exe = llama.get(key)
        if exe:
            cand = Path(exe).with_name("llama-perplexity" + Path(exe).suffix)
            if cand.exists():
                return str(cand)
    return None


def measure(binary: str, model_path: str, gpu_args: list[str], log_path: Path, *, base_file: Path | None = None,
            compare: bool = False, env: dict[str, str] | None = None, timeout_s: float = 1800) -> dict[str, Any]:
    """One llama-perplexity run. base_file without compare: also store the reference probabilities."""
    cmd = [binary, "-m", model_path, "-f", str(text_path()), "-c", str(CTX), "--chunks", str(CHUNKS), *gpu_args]
    if base_file is not None:
        cmd += ["--kl-divergence-base", str(base_file)]
        if compare:
            cmd = [binary, "-m", model_path, "-c", str(CTX), "--chunks", str(CHUNKS), *gpu_args,
                   "--kl-divergence-base", str(base_file), "--kl-divergence"]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout_s,
                       env={**os.environ, **(env or {})})
    out = p.stdout.decode("utf-8", errors="replace")
    log_path.write_text(out, encoding="utf-8")
    if p.returncode != 0:
        tail = [ln for ln in out.splitlines() if ln.strip()][-4:]
        raise RuntimeError("llama-perplexity fehlgeschlagen: " + " | ".join(tail))
    res = parse(out)
    if "ppl" not in res:
        raise RuntimeError("llama-perplexity: keine Perplexität in der Ausgabe")
    res["tokens"] = CHUNKS * CTX
    return res
