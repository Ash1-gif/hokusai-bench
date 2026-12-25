"""Writes one small change into a file."""
import ast
from pathlib import Path


def put(path: Path, line: int, col: int, old: str, new: str) -> bool:
    lines = path.read_text().split("\n")
    raw = lines[line - 1].encode()
    if raw[col:col + len(old.encode())].decode(errors="replace") != old:
        return False
    lines[line - 1] = (raw[:col] + new.encode() + raw[col + len(old.encode()):]).decode()
    text = "\n".join(lines)
    try:
        ast.parse(text)
    except SyntaxError:
        return False
    path.write_text(text)
    return True
