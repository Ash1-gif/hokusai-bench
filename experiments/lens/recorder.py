"""Runs a Python program and writes down what really happened. Started inside the sandbox by engine.py.

  recorder.py <result.json> <trace 0|1> <script.py> [arguments]
Records: files read and written, what was printed, and, with trace, every call of the project's own code with real values.
The first calls of each function are recorded line by line. Values are shortened; library code is left out.
"""
import io
import json
import os
import runpy
import sys
import threading
import time
import traceback

RESULT, TRACE, SCRIPT, ROOT = sys.argv[1], sys.argv[2] == "1", sys.argv[3], os.getcwd()
MAX_CALLS, MAX_LINES, FIRST = 40000, 250, 3


def show(v, n=160) -> str:
    try:
        s = repr(v)
    except Exception:  # noqa: BLE001
        s = f"<{type(v).__name__}>"
    return s if len(s) <= n else s[:n * 2 // 3] + " … " + s[-n // 3:]


def inside(path) -> str | None:
    try:
        p = os.path.realpath(os.path.join(ROOT, os.fsdecode(path)))
    except (TypeError, ValueError):
        return None
    return os.path.relpath(p, ROOT) if p.startswith(ROOT + os.sep) and ".lens" not in p else None


calls, stack, seen, local_names = [], [], {}, {}
files: dict = {}
touched: dict = {}  # file or "output": the calls that read or wrote it


def touch(what: str) -> None:
    if stack and len(touched.setdefault(what, [])) < 200 and stack[-1] not in touched[what][-1:]:
        touched[what].append(stack[-1])


def audit(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = inside(args[0])
        if p and not p.endswith((".pyc", ".py")) and "__pycache__" not in p:
            mode, flags = args[1], args[2] or 0
            writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool(flags & (os.O_WRONLY | os.O_RDWR))
            files.setdefault(p, "write" if writes else "read")
            if writes and files[p] == "read":
                files[p] = "both"
            touch(p)




def mine(code) -> str | None:
    f = local_names.get(code.co_filename)
    if f is None:
        p = inside(code.co_filename)
        f = local_names[code.co_filename] = p if p and p.endswith(".py") and "site-packages" not in p else ""
    return f if f and not (code.co_name.startswith("<") and code.co_name != "<module>") else None


def tracer(frame, event, arg):
    code = frame.f_code
    file = mine(code) if event == "call" else None
    if not file or len(calls) >= MAX_CALLS:
        return None
    k, key = len(calls), (file, code.co_firstlineno, code.co_name)
    names = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
    call = {"n": k, "up": stack[-1] if stack else None, "file": file, "name": code.co_qualname.replace("<locals>.", ""), "line": 0 if code.co_name == "<module>" else code.co_firstlineno,
            "in": {a: show(frame.f_locals.get(a), 200) for a in names if a != "self"}, "out": "?"}
    calls.append(call)
    stack.append(k)
    seen[key] = seen.get(key, 0) + 1
    lines = call.setdefault("lines", []) if seen[key] <= FIRST else None
    state = {"line": frame.f_lineno, "vars": {}}
    skip = set(names) if code.co_name != "<module>" else set()

    def local(fr, ev, value):
        if lines is not None and ev in ("line", "return") and len(lines) < MAX_LINES:
            now = {a: show(b, 110) for a, b in fr.f_locals.items() if not a.startswith("__") and not callable(b) and type(b).__name__ != "module"}
            lines.append((state["line"], {a: b for a, b in now.items() if state["vars"].get(a) != b and not (a in skip and state["line"] == code.co_firstlineno)}))
            state["vars"], state["line"] = now, fr.f_lineno
        if ev == "return":
            call["out"] = show(value, 300)
            if stack and stack[-1] == k:
                stack.pop()
        return local
    return local


class Tee(io.StringIO):
    def write(self, s):
        touch("output")
        return super().write(s)

    def isatty(self):
        return False


printed, crash = Tee(), None
sys.argv = [SCRIPT, *sys.argv[4:]]
sys.path[0] = os.path.dirname(os.path.realpath(SCRIPT))
sys.addaudithook(audit)
real_out, t0 = sys.stdout, time.time()
sys.stdout = printed
if TRACE:
    threading.settrace(tracer)
    sys.settrace(tracer)
try:
    runpy.run_path(SCRIPT, run_name="__main__")
except SystemExit as exc:
    crash = None if exc.code in (None, 0) else f"ended with {exc.code}"
except BaseException as exc:  # noqa: BLE001 - a crash is a result too
    crash = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__.tb_next and exc.__traceback__.tb_next.tb_next))[-1500:].replace(ROOT + os.sep, "")
finally:
    sys.settrace(None)
    sys.stdout = real_out
loaded = sorted({p for m in list(sys.modules.values()) if (f := getattr(m, "__file__", None)) and (p := inside(f)) and p.endswith(".py") and "site-packages" not in p} | {inside(SCRIPT)})
with open(RESULT, "w", encoding="utf-8") as f:
    json.dump({"printed": printed.getvalue()[-200000:], "crash": crash, "files": files, "code": loaded, "calls": calls, "touched": touched, "seconds": round(time.time() - t0, 3)}, f, ensure_ascii=False)
