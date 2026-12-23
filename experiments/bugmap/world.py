"""The things a user can point at, and how each came to be. Runs inside the sandbox (see box.py).

  world.py all                    outputs of all things
  world.py trace <thing>          every call of project code while this thing is made again, with real values
A thing is a stored answer of a model and what the program makes of it: a grade with its reasons, or a drawn picture.
"""
import contextlib
import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ["WORLD"])
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
SRC = str(ROOT / "src")


def things() -> dict:
    import test_golden as g
    from atelier.canvas.core import Canvas
    from atelier.graders import Outcome, get_grader

    out = {}

    def grade(task_id, outcome):
        def make():
            r = get_grader(g.TASKS[task_id])(g.TASKS[task_id], outcome() if callable(outcome) else outcome)
            return {"Punkte": r.score, "bestanden": r.passed, "Begründung": r.details}
        return make

    def tools(task_id, turns):
        def make():
            r = g.play(task_id, turns)
            return {"Punkte": r.score, "bestanden": r.passed, "Begründung": r.details}
        return make

    for task_id, (good, bad) in g.ANSWERS.items():
        if g.TASKS[task_id].grader == "python_tests":  # starts processes of its own
            continue
        for i, text in enumerate([*good, *bad]):
            out[f"{task_id}#{i}"] = (f"Bewertung der Antwort zu „{g.TASKS[task_id].title}“", text, grade(task_id, Outcome(content=text)))
    for task_id, (good, bad) in g.TURNS.items():
        for i, turns in enumerate([*good, *bad]):
            out[f"{task_id}#{i}"] = (f"Bewertung zu „{g.TASKS[task_id].title}“", json.dumps(turns, ensure_ascii=False, default=str), tools(task_id, turns))
    for task_id, (good, bad) in g.SCENES.items():
        for i, shapes in enumerate([good, *bad]):
            out[f"{task_id}#{i}"] = (f"Bewertung der 3D-Szene „{g.TASKS[task_id].title}“", json.dumps(shapes),
                                     grade(task_id, lambda shapes=shapes: Outcome(mock_state={"scene": g._scene(*shapes), "submitted": True})))
    for task_id, spec in g.CREATURE.items():
        spec = {"eyes": {"style": "shiny"}, **spec}

        def draw(spec=spec):
            c = Canvas(palette=dict(g.MONSTER_PALETTE))
            c.new_canvas(32, 32)
            c.build_creature(json.loads(json.dumps(spec)))
            return {"Bild (jeder Buchstabe ist eine Farbe, . ist leer)": c.get_pixel_map()}
        out[f"{task_id}#bild"] = (f"gemaltes Monster, {g.TASKS[task_id].title}", json.dumps(spec), draw)
        out[f"{task_id}#note"] = (f"Bewertung des Monsters, {g.TASKS[task_id].title}", json.dumps(spec), grade(task_id, lambda spec=spec: g._drawn(json.loads(json.dumps(spec)))))
    out["anim.slime_bounce#0"] = ("Bewertung der Animation, Wasserschleim hüpft", "4 Bilder", grade("anim.slime_bounce", Outcome(mock_state={"frames": g._bounce(), "submitted": True})))
    out["anim.slime_bounce#1"] = ("Bewertung der Animation, Bild bewegt sich nicht", "4 gleiche Bilder", grade("anim.slime_bounce", Outcome(mock_state={"frames": [g.GOOD] * 4, "submitted": True})))
    return out


def run(make):
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            return make()
        except Exception as exc:  # noqa: BLE001 - a crash is an output too
            return {"Absturz": f"{type(exc).__name__}: {exc}"[:300]}


def show(v, n=160) -> str:
    try:
        s = repr(v)
    except Exception:  # noqa: BLE001
        s = f"<{type(v).__name__}>"
    return s if len(s) <= n else s[:n * 2 // 3] + " … " + s[-n // 3:]


def mine(code) -> bool:
    return code.co_filename.startswith(SRC) and not code.co_name.startswith("<")


def trace(make, first: int = 3):
    """All calls in order. The first calls of each function are also recorded line by line."""
    calls, stack, seen = [], [], {}

    def inner(k, last):
        state = {"line": last.f_lineno, "vars": {}}
        key = (calls[k]["file"], calls[k]["name"], calls[k]["line"])
        seen[key] = seen.get(key, 0) + 1
        lines = calls[k].setdefault("lines", []) if seen[key] <= first else None

        def note(frame, line):
            new = {a: show(b, 110) for a, b in frame.f_locals.items()}
            diff = {a: b for a, b in new.items() if state["vars"].get(a) != b}
            lines.append((line, diff))
            state["vars"] = new

        def local(frame, event, arg):
            if lines is not None and event in ("line", "return") and len(lines) < 250:
                note(frame, state["line"])
                state["line"] = frame.f_lineno
            if event == "return":
                calls[k]["out"] = show(arg, 300)
                stack.pop()
            return local
        return local

    def tracer(frame, event, arg):
        code = frame.f_code
        if event != "call" or not mine(code) or len(calls) > 60000:
            return None
        k = len(calls)
        names = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
        calls.append({"n": k, "up": stack[-1] if stack else None, "file": code.co_filename[len(SRC) + 9:], "name": code.co_qualname.replace("<locals>.", ""),
                      "line": code.co_firstlineno, "in": {a: show(frame.f_locals.get(a), 200) for a in names if a not in ("self",)}, "out": "?"})
        stack.append(k)
        return inner(k, frame)
    sys.settrace(tracer)
    try:
        out = run(make)
    finally:
        sys.settrace(None)
    return out, calls


if __name__ == "__main__":
    T = things()
    if sys.argv[1] == "all":
        res = {k: run(v[2]) for k, v in T.items()}
        if "--about" in sys.argv:
            res = {k: {"about": T[k][0], "input": T[k][1], "output": v} for k, v in res.items()}
        print(json.dumps(res, ensure_ascii=False))
    elif sys.argv[1] == "trace":
        out, calls = trace(T[sys.argv[2]][2])
        print(json.dumps({"output": out, "calls": calls}, ensure_ascii=False))
