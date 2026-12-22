"""Company pictures for the model tiles, from the public avatars on Hugging Face.

The app never contains them (they are trademarks). They are fetched once, only when somebody already uses
Hugging Face (search or download), kept as small PNG files and shown from there without a network.
Asked for are always all companies of the list, never the models on this PC, and never with the access token.
"""

from __future__ import annotations

import base64
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from atelier.config import data_dir
from atelier.hub import HF

ORGS = ("google", "Qwen", "openai", "LiquidAI", "nvidia", "zai-org", "microsoft", "ibm-granite", "meta-llama",
        "mistralai", "deepseek-ai")
SIDE, LIMIT = 128, 1 << 20


def folder() -> Path:
    return data_dir() / "logos"


def cached() -> dict[str, str]:
    """Organisation to picture as a data address, only what is already on this PC."""
    return {o: "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()
            for o in ORGS if (p := folder() / f"{o}.png").is_file()}


def _host_ok(url: str) -> bool:
    u = urlsplit(url)
    return u.scheme == "https" and (u.hostname or "").endswith((".huggingface.co", ".hf.co"))


def _fetch(c: httpx.Client, org: str) -> None:
    from PIL import Image
    try:
        r = c.get(f"{HF}/api/organizations/{org}/avatar")
        r.raise_for_status()
        url = r.json().get("avatarUrl") or ""
        if not _host_ok(url):
            return
        r = c.get(url)
        r.raise_for_status()
        if len(r.content) > LIMIT:
            return
        with Image.open(io.BytesIO(r.content), formats=("PNG", "JPEG", "WEBP")) as im:
            im = im.convert("RGBA")
            im.thumbnail((SIDE, SIDE))
            # Some logos are black on nothing: a white ground keeps them visible on a dark page.
            ground = Image.new("RGBA", (SIDE, SIDE), "white")
            ground.alpha_composite(im, ((SIDE - im.width) // 2, (SIDE - im.height) // 2))
        tmp = folder() / f"{org}.part"
        ground.convert("RGB").save(tmp, "PNG")
        tmp.replace(folder() / f"{org}.png")
    except (httpx.HTTPError, OSError, ValueError, AttributeError, Image.DecompressionBombError):
        return  # the coloured tile stays


def fetch(c: httpx.Client | None = None) -> dict[str, str]:
    """Load what is missing. A company that fails is left out, never an error."""
    folder().mkdir(parents=True, exist_ok=True)
    missing = [o for o in ORGS if not (folder() / f"{o}.png").is_file()]
    if missing:
        c = c or httpx.Client(timeout=10, headers={"User-Agent": "atelier-bench"})
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda o: _fetch(c, o), missing))
    return cached()
