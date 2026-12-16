"""Build the packaged core (one folder) for the app installer: packaging/dist/bench/.

Needs PyInstaller (build tool only, not a runtime dependency of the core):
    uv pip install pyinstaller && python packaging/build_core.py
Then the app bundles the folder as resource `core/` (see app/src-tauri/tauri.release.conf.json).
"""

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Standard library modules that model-written code in the sandbox may import (Suite B code tasks).
# PyInstaller only packs what the core imports itself, so these are listed explicitly.
SANDBOX_STDLIB = [
    "array", "bisect", "collections", "copy", "dataclasses", "datetime", "decimal", "enum", "fractions",
    "functools", "heapq", "itertools", "json", "math", "operator", "random", "re", "statistics", "string",
    "textwrap", "typing", "unittest", "doctest", "unicodedata", "csv", "io", "struct", "abc", "contextlib",
    "graphlib", "numbers", "pprint", "queue", "time", "zoneinfo", "hashlib", "base64", "difflib",
]


def bundle_openssl(dest: Path) -> None:
    """The downloaded llama.cpp Linux builds need OpenSSL 3; ship it for systems that lack it."""
    dest.mkdir(parents=True, exist_ok=True)
    for lib in ("libssl.so.3", "libcrypto.so.3"):
        found = next((Path(d) / lib for d in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib",
                                               "/lib/x86_64-linux-gnu") if (Path(d) / lib).is_file()), None)
        if not found:
            sys.exit(f"{lib} not found on the build machine")
        shutil.copy2(found.resolve(), dest / lib)


def main() -> None:
    work = HERE / "build"
    dist = HERE / "dist"
    shutil.rmtree(dist / "bench", ignore_errors=True)
    cmd = [sys.executable, "-m", "PyInstaller", str(HERE / "entry.py"), "--name", "bench", "--onedir",
           "--noconfirm", "--clean", "--console", "--workpath", str(work), "--distpath", str(dist),
           "--specpath", str(work),
           "--collect-all", "atelier",
           "--copy-metadata", "mcp", "--collect-submodules", "jsonschema", "--collect-data", "jsonschema_specifications",
           "--collect-submodules", "rich._unicode_data"]
    for m in SANDBOX_STDLIB:
        cmd += ["--hidden-import", m]
    subprocess.run(cmd, check=True)
    if sys.platform.startswith("linux"):
        bundle_openssl(dist / "bench" / "_internal" / "compat")
    exe = dist / "bench" / ("bench.exe" if sys.platform == "win32" else "bench")
    out = subprocess.run([str(exe), "detect", "--json", "-"], capture_output=True, text=True, timeout=120)
    if out.returncode != 0 or "profile" not in out.stdout:
        sys.exit(f"Smoke test failed:\n{out.stdout[-2000:]}\n{out.stderr[-2000:]}")
    print(f"OK: {exe}")


if __name__ == "__main__":
    main()
