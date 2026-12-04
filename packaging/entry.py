"""Entry point of the packaged core (PyInstaller). Behaves like the `bench` CLI.

The packaged core has no separate Python interpreter, so two internal subprocess calls are
handled here too:
- `bench -m atelier.canvas.mcp_server …` starts the MCP workbench (used by mcp_bridge).
- `bench -E -s -B script.py` runs a script for the code sandbox (used by sandbox.run_python).
"""

import runpy
import sys


def utf8_stdio() -> None:
    """Write stdout/stderr as UTF-8. The packaged core ignores PYTHONIOENCODING (PyInstaller runs
    isolated from PYTHON* variables), so on Windows it would fall back to cp1252 and fail on the
    banner's block characters and on many model answers."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main() -> None:
    utf8_stdio()
    args = sys.argv[1:]
    if args[:1] == ["-m"] and len(args) >= 2:
        sys.argv = [args[1], *args[2:]]
        runpy.run_module(args[1], run_name="__main__", alter_sys=True)
        return
    if args and args[0] in ("-E", "-s", "-B"):
        while args and args[0] in ("-E", "-s", "-B"):
            args.pop(0)
        sys.argv = args
        sys.path.insert(0, ".")
        runpy.run_path(args[0], run_name="__main__")
        return
    from atelier.cli import main as cli_main

    cli_main()


if __name__ == "__main__":
    main()
