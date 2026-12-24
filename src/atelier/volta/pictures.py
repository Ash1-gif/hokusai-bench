"""Pictures the user gives Volta: check them, keep them with the chat, hand them to a model that can see.

A message keeps only file names under "images". The pictures themselves join on the way to the model (seen()).
"""

from __future__ import annotations

import base64
import binascii
import io
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from atelier.volta.tools import ToolError

MOST, BYTES, THUMB, SIDE = 4, 8 * 2**20, 90_000, 4096
WIDE, SMALL = 1024, 480  # longest side of a picture from a tool: for the model, and in the talk
DATA = re.compile(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)")


def store(folder: Path, order: str, pictures: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Save the pictures of one order. Returns their file names and small versions for the talk."""
    from PIL import Image
    names, thumbs = [], []
    for i, p in enumerate(pictures[:MOST]):
        m = DATA.fullmatch(str(p.get("data") or ""))
        try:
            raw = base64.b64decode(m[2], validate=True) if m else b""
            if not raw or len(raw) > BYTES:
                raise ValueError
            with Image.open(io.BytesIO(raw), formats=[m[1].upper()]) as im:
                if max(im.size) > SIDE:
                    raise ValueError
                im.verify()
        except (ValueError, OSError, SyntaxError, binascii.Error):
            raise ToolError("This picture cannot be read. PNG, JPEG and WebP work.") from None
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{order}-{i}.{m[1]}"
        (folder / name).write_bytes(raw)
        names.append(name)
        small = str(p.get("thumb") or "")
        thumbs.append(small if len(small) < THUMB and DATA.fullmatch(small) else "")
    return names, thumbs


def given(folder: Path, step: str, pictures: list[str]) -> tuple[list[str], list[str]]:
    """Pictures a tool returned (base64), made smaller, because each one costs context. What cannot be read is left out."""
    from PIL import Image
    names, thumbs = [], []
    for i, data in enumerate(pictures[:MOST]):
        try:
            raw = base64.b64decode(data, validate=True)
            if len(raw) > 4 * BYTES:
                continue
            with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as im:
                if max(im.size) > 2 * SIDE:
                    continue
                im = im.convert("RGBA")
                flat = Image.new("RGB", im.size, "white")
                flat.paste(im, mask=im.getchannel("A"))
        except (ValueError, OSError, SyntaxError, binascii.Error, Image.DecompressionBombError):
            continue
        flat.thumbnail((WIDE, WIDE))
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{step}-{i}.jpeg"
        flat.save(folder / name, "JPEG", quality=88)
        flat.thumbnail((SMALL, SMALL))
        small = io.BytesIO()
        flat.save(small, "JPEG", quality=76)
        names.append(name)
        thumbs.append("data:image/jpeg;base64," + base64.b64encode(small.getvalue()).decode())
    return names, thumbs


def seen(msgs: list[dict[str, Any]], folder: Path, eyes: bool) -> list[dict[str, Any]]:
    """The messages as the server wants them."""
    out = []
    for m in msgs:
        names = m.get("images")
        if not names:
            out.append(m)
            continue
        plain, parts = {k: v for k, v in m.items() if k != "images"}, []
        for n in names if eyes else []:
            f = folder / Path(n).name
            if f.is_file():
                parts.append({"type": "image_url", "image_url": {"url": f"data:image/{f.suffix[1:]};base64,{base64.b64encode(f.read_bytes()).decode()}"}})
        out.append({**plain, "content": [*parts, {"type": "text", "text": m["content"]}] if parts else m["content"] + "\n\n(There was a picture here. You cannot see it.)"})
    return out


def clipboard() -> str:
    """The picture in the clipboard as a data URL. Only needed on Linux, where the web view does not always hand it over."""
    if not sys.platform.startswith("linux"):
        return ""
    for tool, args in (("wl-paste", ["-n", "-t", "image/png"]), ("xclip", ["-selection", "clipboard", "-t", "image/png", "-o"])):
        if path := shutil.which(tool):
            try:
                r = subprocess.run([path, *args], capture_output=True, timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if r.returncode == 0 and r.stdout[:4] == b"\x89PNG" and len(r.stdout) < 40 * 2**20:
                return "data:image/png;base64," + base64.b64encode(r.stdout).decode()
    return ""
