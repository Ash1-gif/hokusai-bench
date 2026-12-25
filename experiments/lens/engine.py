"""Actions on the ontology. None of them needs a model.

  run     start the program, remember everything it made and how
  remake  make an old thing again with its old input and today's code, in a sandbox, without the user
  check   remake all things and show what looks different now, and which change to the code did it
  why     go back from a thing to its run, its inputs and the functions behind it
"""
import ast
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from store import Store, sha

HERE = Path(__file__).resolve().parent
SKIP = {".lens", ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "dist", "build"}
SMALL = 5_000_000
MAIN = "(Hauptteil)"


def _limit():
    resource.setrlimit(resource.RLIMIT_AS, (3 * 2**30,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (120, 120))


def sources(project: Path) -> dict[str, bytes]:
    out = {}
    for d, sub, names in os.walk(project):
        sub[:] = [s for s in sub if s not in SKIP and not s.startswith(".")]
        for n in names:
            if n.endswith(".py"):
                p = Path(d, n)
                out[str(p.relative_to(project))] = p.read_bytes()
    return out


def functions(source: str) -> list[dict]:
    """All functions with first line (as Python counts it, decorators included), last line and full name."""
    out = []

    def walk(node, prefix):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                first = min([n.lineno] + [d.lineno for d in n.decorator_list])
                out.append({"name": prefix + n.name, "line": first, "end": n.end_lineno, "doc": (ast.get_docstring(n) or "").split("\n")[0]})
                walk(n, prefix + n.name + ".")
            elif isinstance(n, ast.ClassDef):
                walk(n, prefix + n.name + ".")
            else:
                walk(n, prefix)
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    walk(tree, "")
    lines = source.split("\n")
    for f in out:
        f["lines"] = list(range(f["line"], f["end"] + 1))
    inside = {n for f in out for n in f["lines"]}
    main = [n for n in range(1, len(lines) + 1) if n not in inside and lines[n - 1].strip()]
    if main:  # code outside of functions counts as one: line 0
        out.append({"name": MAIN, "line": 0, "end": main[-1], "doc": (ast.get_docstring(tree) or "").split("\n")[0], "lines": main})
    return out


def start(work: Path, command: list[str], stdin: bytes, trace: bool, timeout: float = 60) -> dict:
    """Run a script in a folder of its own. Linux: no network, no home folder. The folder itself is a throw-away copy."""
    with tempfile.TemporaryDirectory(prefix="lens-") as tmp:
        shutil.copy(HERE / "recorder.py", tmp)
        home, args = str(Path.home()), ["{tmp}/recorder.py", "{tmp}/result.json", "1" if trace else "0", *command]
        if shutil.which("bwrap"):
            py = Path(sys.executable)
            cmd = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", home, "--tmpfs", "/tmp", "--tmpfs", "/run"]
            keep = {str(Path(sys.prefix)), str(Path(sys.base_prefix).resolve())}
            if py.is_symlink() and str(py.readlink()).startswith(home):
                keep.add(str(py.readlink().parent.parent))
            for k in sorted(keep):
                if k.startswith((home, "/tmp")):
                    cmd += ["--ro-bind", k, k]
            cmd += ["--bind", str(work), "/tmp/work", "--bind", tmp, "/tmp/lens", "--unshare-all", "--die-with-parent", "--clearenv", "--setenv", "HOME", "/tmp",
                    "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8", "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--setenv", "PYTHONHASHSEED", "0",
                    "--chdir", "/tmp/work", sys.executable, *[a.replace("{tmp}", "/tmp/lens") for a in args]]
            env = None
        else:  # no sandbox on this system yet: own folder and limits only
            cmd, env = [sys.executable, *[a.replace("{tmp}", tmp) for a in args]], {**os.environ, "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            p = subprocess.run(cmd, cwd=work, env=env, input=stdin, capture_output=True, timeout=timeout, preexec_fn=_limit if sys.platform != "win32" else None)
        except subprocess.TimeoutExpired:
            return {"printed": "", "crash": f"not finished after {timeout:.0f} s", "files": {}, "code": [], "calls": [], "seconds": timeout}
        f = Path(tmp, "result.json")
        if not f.exists():
            return {"printed": "", "crash": p.stderr.decode(errors="replace")[-800:] or "stopped without a result", "files": {}, "code": [], "calls": [], "seconds": 0}
        return json.loads(f.read_text(encoding="utf-8"))


def things_of(work: Path, r: dict) -> dict[str, bytes]:
    """What a person can look at after a run."""
    text = r["printed"] + (f"\n[stopped] {r['crash']}" if r["crash"] else "")
    out = {"output": text.encode()} if text.strip() else {}
    for p, how in r["files"].items():
        f = work / p
        if how in ("write", "both") and f.is_file() and f.stat().st_size < SMALL:
            out[p] = f.read_bytes()
    return out


class Engine:
    def __init__(self, project: Path):
        self.project = Path(project).resolve()
        self.db = Store(self.project)

    def copy(self, to: Path, code: dict[str, bytes] | None = None, inputs: dict[str, str] | None = None) -> Path:
        """A folder with the project's code and the files a run needs, exactly as they were."""
        for p, data in (code or sources(self.project)).items():
            (to / p).parent.mkdir(parents=True, exist_ok=True)
            (to / p).write_bytes(data)
        for p, h in (inputs or {}).items():
            (to / p).parent.mkdir(parents=True, exist_ok=True)
            (to / p).write_bytes(self.db.read(h))
        return to

    def run(self, command: list[str], stdin: bytes = b"") -> dict:
        """The user's own start. Works on a copy, then puts the written files into the project."""
        db = self.db
        with tempfile.TemporaryDirectory(prefix="lens-run-") as tmp:
            work = Path(tmp)
            before = {}
            for d, sub, names in os.walk(self.project):
                sub[:] = [s for s in sub if s not in SKIP and not s.startswith(".")]
                for n in names:
                    p = Path(d, n)
                    if p.stat().st_size < SMALL:
                        rel = str(p.relative_to(self.project))
                        before[rel] = p.read_bytes()
            self.copy(work, before)
            r = start(work, command, stdin, True)
            made = things_of(work, r)
            for p, data in made.items():
                if p != "output":
                    (self.project / p).parent.mkdir(parents=True, exist_ok=True)
                    (self.project / p).write_bytes(data)
        run = db.next("run")
        inputs = {p: db.blob(before[p]) for p, how in r["files"].items() if how in ("read", "both") and p in before}
        code = {p: db.blob(data) for p, data in before.items() if p.endswith(".py")}
        n = db.put("run", run, command=command, stdin=db.blob(stdin), inputs=inputs, code=code, seconds=r["seconds"], crash=r["crash"])
        for p, h in inputs.items():
            db.link(n, "read", db.put("input", f"{p}@{h}", path=p, hash=h), n)
        ids = self.map_calls(n, r["calls"], {p: before[p].decode(errors="replace") for p in code}, command[0])
        by = {what: {ids[c["file"], c["line"]] for k in ks if (c := r["calls"][k]) and (c["file"], c["line"]) in ids} for what, ks in r.get("touched", {}).items()}
        for p, h in inputs.items():
            for f in by.get(p, ()):
                db.link(f, "opened", db.put("input", f"{p}@{h}"), n)
        for name, data in made.items():
            v = self.version(name, data, n)
            for f in by.get(name, ()):
                db.link(f, "wrote", v, n)
        db.log("run", run=run, command=command, things=list(made))
        return {"run": run, "things": {k: v.decode(errors="replace") for k, v in made.items()}, "crash": r["crash"], "functions": len({(c["file"], c["name"]) for c in r["calls"]})}

    def version(self, name: str, data: bytes, run: int) -> int:
        db, h = self.db, self.db.blob(data)
        t = db.put("thing", name)
        v = db.put("version", f"{name}@{h}", thing=name, hash=h)
        db.link(v, "of", t, run)
        db.link(v, "made_by", run, run)
        return v

    def map_calls(self, run: int, calls: list[dict], code: dict[str, str], run_script: str) -> dict:
        db, known, ids = self.db, {}, {}
        for p, src in code.items():
            for f in functions(src):
                known[(p, f["line"])] = {**f, "source": "\n".join(src.split("\n")[n - 1] for n in f["lines"])}
        count: dict = {}
        for c in calls:
            f = known.get((c["file"], c["line"]))
            if not f or c["line"] == 0 and c["file"] != run_script:  # the main part of an imported file only defines things
                continue
            if (c["file"], c["line"]) not in ids:
                fid = db.put("function", f"{c['file']}:{f['name']}@{sha(f['source'])}", file=c["file"], name=f["name"], line=f["line"], doc=f["doc"], example={"in": c["in"], "out": c["out"]})
                fil = db.put("code", f"{c['file']}@{sha(code[c['file']])}", path=c["file"], hash=sha(code[c["file"]]))
                db.link(fid, "in", fil, run)
                db.link(run, "used", fil, run)
                ids[(c["file"], c["line"])] = fid
            count[(c["file"], c["line"])] = count.get((c["file"], c["line"]), 0) + 1
            if c["up"] is not None:
                u = calls[c["up"]]
                if (u["file"], u["line"]) in ids and (u["file"], u["line"]) != (c["file"], c["line"]):
                    db.link(ids[(u["file"], u["line"])], "called", ids[(c["file"], c["line"])], run)
        for k, i in ids.items():
            db.link(run, "ran", i, run, times=count[k])
        return ids

    def remake(self, run: dict, code: dict[str, bytes] | None = None, trace: bool = False) -> tuple[dict[str, bytes], dict]:
        """An old run again: old command, old inputs, but today's code (or the code given)."""
        with tempfile.TemporaryDirectory(prefix="lens-again-") as tmp:
            work = self.copy(Path(tmp), code or sources(self.project), run["inputs"])
            r = start(work, run["command"], self.db.read(run["stdin"]), trace)
            return things_of(work, r), r

    def latest(self) -> list[dict]:
        """The newest version of each thing for each different way it was made (command and inputs)."""
        found: dict = {}
        for t in self.db.find("thing"):
            for v in self.db.versions(t["key"]):
                found[(t["key"], json.dumps([v["run"]["command"], v["run"]["inputs"], v["run"]["stdin"]], sort_keys=True))] = v
        return list(found.values())

    def check(self) -> list[dict]:
        """Which things look different with today's code? And which changed function did it?"""
        out, now = [], sources(self.project)
        done: dict = {}
        for v in self.latest():
            run = v["run"]
            if run["key"] not in done:
                a, _ = self.remake(run, now)
                again, _ = self.remake(run, now)
                done[run["key"]] = (a, again)
            a, again = done[run["key"]]
            new = a.get(v["thing"], b"")
            if again.get(v["thing"], b"") != new:
                out.append({"thing": v["thing"], "run": run["key"], "state": "never the same twice"})
            elif sha(new) != v["hash"]:
                out.append({"thing": v["thing"], "run": run["key"], "state": "different", "was": self.db.read(v["hash"]).decode(errors="replace"), "now": new.decode(errors="replace"),
                            "because": self.blame(v, run, now)})
            else:
                out.append({"thing": v["thing"], "run": run["key"], "state": "same"})
        self.db.log("check", different=[x["thing"] for x in out if x["state"] == "different"])
        return out

    def blame(self, v: dict, run: dict, now: dict[str, bytes]) -> list[dict]:
        """Smallest set of code changes that makes the thing look different. Tries them out instead of guessing."""
        old = {p: self.db.read(h) for p, h in run["code"].items()}
        parts = changes(old, now)

        def differs(some) -> bool:
            made, _ = self.remake(run, apply(old, some))
            return sha(made.get(v["thing"], b"")) != v["hash"]
        return [{"file": c["file"], "name": c["name"], "old": c["old"], "new": c["new"]} for c in smallest(parts, differs)]


def pieces(source: str) -> list[tuple[str, list[str]]]:
    """A file cut into top-level pieces: functions, methods, and the text between."""
    lines, cuts = source.split("\n"), []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return [("(whole file)", lines)]
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            cuts.append((min([n.lineno] + [d.lineno for d in n.decorator_list]), n.end_lineno, n.name))
        elif isinstance(n, ast.ClassDef):
            for m in n.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    cuts.append((min([m.lineno] + [d.lineno for d in m.decorator_list]), m.end_lineno, f"{n.name}.{m.name}"))
    out, at = [], 1
    for a, z, name in cuts:
        if a > at:
            out.append((f"(before {name})", lines[at - 1:a - 1]))
        out.append((name, lines[a - 1:z]))
        at = z + 1
    return out + [("(end of file)", lines[at - 1:])]


def changes(old: dict[str, bytes], new: dict[str, bytes]) -> list[dict]:
    """Line groups that differ, each with the function it belongs to."""
    import difflib
    out = []
    for p in sorted(set(old) | set(new)):
        a, b = old.get(p, b"").decode(errors="replace"), new.get(p, b"").decode(errors="replace")
        if a == b:
            continue
        x, y = a.split("\n"), b.split("\n")
        where = [name for name, lines in pieces(b) for _ in lines]
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
            if tag != "equal":
                out.append({"file": p, "name": where[min(j1, len(where) - 1)] if where else "", "at": (i1, i2), "old": "\n".join(x[i1:i2]), "new": "\n".join(y[j1:j2]), "lines": y[j1:j2], "fresh": p not in old})
    return out


def apply(old: dict[str, bytes], some: list[dict]) -> dict[str, bytes]:
    out = dict(old)
    for p in {c["file"] for c in some}:
        lines = old.get(p, b"").decode(errors="replace").split("\n")
        for c in sorted((c for c in some if c["file"] == p), key=lambda c: -c["at"][0]):
            lines[c["at"][0]:c["at"][1]] = c["lines"]
        out[p] = "\n".join(lines).encode()
    return out


def smallest(parts: list[dict], differs, limit: int = 120) -> list[dict]:
    """Delta debugging: the fewest changes that still cause the difference."""
    tries = 0
    if not parts or not differs(parts):
        return []
    n = 2
    while len(parts) > 1 and tries < limit:
        size = max(1, len(parts) // n)
        groups = [parts[i:i + size] for i in range(0, len(parts), size)]
        for g in groups:
            tries += 1
            if differs(g):
                parts, n = g, 2
                break
        else:
            for g in groups if len(groups) > 2 else []:
                rest = [c for c in parts if c not in g]
                tries += 1
                if differs(rest):
                    parts, n = rest, max(n - 1, 2)
                    break
            else:
                if size == 1:
                    break
                n = min(len(parts), n * 2)
    return parts
