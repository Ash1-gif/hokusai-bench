"""Markdown files of a project for the preview in the app: list them, read one with its pictures.

Each call is a short process of its own (bench volta <project> --docs | --read | --link), so it also works while
Volta is busy with an order.
"""

from __future__ import annotations

import base64
import re
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from atelier.volta import tools as T

ENDS = (".md", ".markdown", ".mdx")
PICTURES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".gif": "gif", ".webp": "webp", ".svg": "svg+xml"}
ONE, ALL = 3_000_000, 10_000_000  # bytes of pictures, each and together
LINK = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)|<img\b[^>]*?\bsrc=[\"']([^\"']+)", re.I)


def docs(root: Path) -> list[dict[str, Any]]:
    """README first, then the newest."""
    found = [f for f in T.files(root) if f.suffix.lower() in ENDS and f.resolve().is_relative_to(root)]
    found.sort(key=lambda f: (f.parent != root or f.stem.lower() != "readme", -f.stat().st_mtime))
    return [{"name": T.rel(root, f), "at": f.stat().st_mtime} for f in found[:60]]


def read(root: Path, name: str) -> dict[str, Any]:
    p = T.inside(root, name)
    if p.suffix.lower() not in ENDS:
        raise T.ToolError(f"{name} is not a Markdown file")
    p, text = T.existing(root, name)
    pictures, left = {}, ALL
    for a, b in LINK.findall(text):
        src = a or b
        if src in pictures or urlsplit(src).scheme or src.startswith("//"):
            continue  # nothing is loaded from the internet
        path = unquote(src.split("#")[0].split("?")[0])
        try:
            f = T.inside(root, path.lstrip("/") if path.startswith("/") else (p.parent / path).relative_to(root).as_posix())
            size = f.stat().st_size
        except (OSError, ValueError, T.ToolError):
            continue
        kind = PICTURES.get(f.suffix.lower())
        if kind and f.is_file() and size <= min(ONE, left):
            left -= size
            pictures[src] = f"data:image/{kind};base64,{base64.b64encode(f.read_bytes()).decode()}"
    return {"name": T.rel(root, p), "text": text, "pictures": pictures}


def link(url: str) -> None:
    """A link the user clicked, in the browser of the user."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise T.ToolError("only web links open in the browser")
    webbrowser.open(url)


def answer(project: str, args: Any) -> int:
    import json

    def say(**d: Any) -> None:
        print(json.dumps(d, ensure_ascii=False), flush=True)
    try:
        root = Path(project).expanduser().resolve()
        if args.git or args.commit:
            from atelier.volta import git
            say(event="git", **git.answer(root, args))
        elif args.link:
            link(args.link)
        elif args.read:
            say(event="doc", **read(root, args.read))
        else:
            say(event="docs", items=docs(root))
    except (T.ToolError, OSError) as exc:
        say(event="error", message=str(exc))
        return 1
    return 0
