"""Automatic graders. Each takes (task, outcome) and returns a Grade with score 0-100."""

from __future__ import annotations

import importlib.util
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import jsonschema

from atelier import pixel


@dataclass
class Outcome:
    """What the artist delivered for one attempt."""
    content: str = ""
    reasoning: str = ""
    tool_trace: list[dict[str, Any]] = field(default_factory=list)
    final_turn_calls: list[list[dict[str, Any]]] = field(default_factory=list)
    mock_state: dict[str, Any] = field(default_factory=dict)


@dataclass
class Grade:
    score: float
    passed: bool
    details: str = ""
    artifacts: dict[str, bytes] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)


GRADERS: dict[str, Callable[..., Grade]] = {}


def grader(name: str):
    def deco(fn):
        GRADERS[name] = fn
        return fn
    return deco


def strip_thinking(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")


def _num(s: str) -> float:
    return float(s.replace(",", "."))


@grader("numbers")
def numbers(task, outcome: Outcome) -> Grade:
    """Compare the numbers after the answer marker (or the last N numbers) with the solution."""
    expected = [float(x) for x in task.grader_args["expected"]]
    marker = task.grader_args.get("marker", "ANTWORT:")
    text = strip_thinking(outcome.content)
    idx = text.upper().rfind(marker.upper())
    if idx >= 0:
        tail = text[idx + len(marker):]
        found = [_num(n) for n in NUM_RE.findall(tail)][: len(expected)]
        if len(found) < len(expected):  # "15,66" are two answers here, not a decimal
            found = [_num(n) for n in NUM_RE.findall(tail.replace(",", " "))][: len(expected)]
        where = "nach Marker"
    else:
        found = [_num(n) for n in NUM_RE.findall(text)][-len(expected):]
        where = "ohne Marker"
    hits = sum(1 for e, f in zip(expected, found) if abs(e - f) < 1e-6)
    score = 100.0 * hits / len(expected)
    if idx < 0:
        score *= 0.8  # format not followed
    return Grade(round(score, 1), hits == len(expected) and idx >= 0,
                 f"{hits}/{len(expected)} richtig ({where}); gefunden {found}, erwartet {expected}")


def mentions(text: str, term: str) -> bool:
    """Case-insensitive search. A term that starts or ends with a digit must not be part of a longer number: 14 is not in 141."""
    before, after = r"(?<!\d)0?" if term[:1].isdigit() else "", r"(?!\d)" if term[-1:].isdigit() else ""
    return re.search(before + re.escape(term) + after, text, re.I) is not None


def extract_json(text: str) -> Any:
    text = strip_thinking(text)
    blocks = re.findall(r"```(?:json)?\s*\n(.*?)```", text, re.S)
    for cand in blocks + [text]:
        cand = cand.strip()
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            pass
        # The outermost bracket comes first: after a sentence, an object with a list inside is an object, not the list.
        for opener, closer in sorted((("[", "]"), ("{", "}")), key=lambda q: cand.find(q[0]) % (len(cand) + 1)):
            a, b = cand.find(opener), cand.rfind(closer)
            if 0 <= a < b:
                try:
                    return json.loads(cand[a:b + 1])
                except json.JSONDecodeError:
                    pass
    raise ValueError("kein gültiges JSON gefunden")


@grader("json_schema")
def json_schema(task, outcome: Outcome) -> Grade:
    schema = task.response_schema or task.grader_args["schema"]
    try:
        data = extract_json(outcome.content)
    except ValueError as exc:
        return Grade(0, False, str(exc))
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    if not errors:
        return Grade(100, True, "parst und erfüllt das Schema")
    first = errors[0]
    loc = "/".join(str(p) for p in first.path) or "(Wurzel)"
    return Grade(40, False, f"parst, aber {len(errors)} Schemafehler; erster bei {loc}: {first.message[:120]}")


@grader("keywords")
def keywords(task, outcome: Outcome) -> Grade:
    """Every group needs at least one hit (case-insensitive)."""
    text = strip_thinking(outcome.content)
    groups = task.grader_args["groups"]
    hits = [any(mentions(text, k) for k in group) for group in groups]
    score = 100.0 * sum(hits) / len(groups)
    missing = [group[0] for group, ok in zip(groups, hits) if not ok]
    return Grade(round(score, 1), all(hits),
                 "alle Begriffe genannt" if all(hits) else f"fehlt: {', '.join(missing)}")


BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
WORD_RE = re.compile(r"[\wÄÖÜäöüß'-]+")


def _words(text: str) -> list[str]:
    return WORD_RE.findall(text)


def _check_rule(rule: dict[str, Any], text: str) -> tuple[bool, str]:
    """One verifiable instruction. Returns (kept, short label for the report)."""
    kind = rule["kind"]
    lines = [ln.rstrip() for ln in text.strip().splitlines() if ln.strip()]
    bullets = [ln for ln in lines if BULLET_RE.match(ln)]
    lower = text.lower()
    if kind == "bullets":
        return len(bullets) == rule["count"], f"{rule['count']} Stichpunkte ({len(bullets)})"
    if kind == "bullet_max_words":
        worst = max((len(_words(BULLET_RE.sub("", b))) for b in bullets), default=0)
        return bool(bullets) and worst <= rule["n"], f"Stichpunkte ≤ {rule['n']} Wörter (max. {worst})"
    if kind == "lines":
        return len(lines) == rule["count"], f"{rule['count']} Zeilen ({len(lines)})"
    if kind == "words":
        n = len(_words(text))
        return rule.get("min", 0) <= n <= rule.get("max", 10**9), \
            f"{rule.get('min', 0)}–{rule.get('max', '∞')} Wörter ({n})"
    if kind == "forbidden":
        start = "" if rule.get("inside") else r"\b"  # inside: also forbidden within longer words
        hit = [w for w in rule["words"] if re.search(start + re.escape(w.lower()), lower)]
        return not hit, "verboten: " + ", ".join(rule["words"]) + (f" (gefunden: {', '.join(hit)})" if hit else "")
    if kind == "required":
        miss = [w for w in rule["words"] if w.lower() not in lower]
        return not miss, "nötig: " + ", ".join(rule["words"]) + (f" (fehlt: {', '.join(miss)})" if miss else "")
    if kind == "word_count":
        n = sum(1 for w in _words(lower) if w == rule["word"].lower())
        return n == rule["count"], f"„{rule['word']}“ genau {rule['count']}× ({n}×)"
    if kind == "first_line":
        first = lines[0].strip() if lines else ""
        return bool(re.fullmatch(rule["regex"], first)), f"erste Zeile: {rule.get('label', rule['regex'])}"
    if kind == "last_line":
        last = lines[-1].strip() if lines else ""
        return last == rule["text"], f"letzte Zeile „{rule['text']}“"
    if kind == "no_char":
        n = text.count(rule["char"])
        return n == 0, f"kein „{rule['char']}“ ({n}×)"
    if kind == "lowercase":
        return not any(c.isupper() for c in text), "nur Kleinbuchstaben"
    raise ValueError(f"unbekannte Regel '{kind}'")


@grader("instructions")
def instructions(task, outcome: Outcome) -> Grade:
    """Verifiable instructions (format, length, words). Score = share of rules kept; passed = all kept."""
    text = strip_thinking(outcome.content)
    text = re.sub(r"^```\w*\n|\n```$", "", text.strip())  # a code fence around the whole answer is tolerated
    rules = task.grader_args["rules"]
    if not text.strip():  # nothing written keeps every "must not contain" rule, but it is no answer
        return Grade(0, False, "leere Antwort", extra={"rules_kept": 0, "rules_total": len(rules)})
    results = [_check_rule(r, text) for r in rules]
    kept = sum(ok for ok, _ in results)
    broken = [label for ok, label in results if not ok]
    return Grade(round(100.0 * kept / len(rules), 1), kept == len(rules),
                 f"{kept}/{len(rules)} Regeln eingehalten" + (" · verletzt: " + "; ".join(broken) if broken else ""),
                 extra={"rules_kept": kept, "rules_total": len(rules)})


@grader("pixel_grid")
def pixel_grid(task, outcome: Outcome) -> Grade:
    a = task.grader_args
    w, h = int(a.get("width", 16)), int(a.get("height", 16))
    palette = pixel.get_palette(a.get("palette"))
    grid = pixel.extract_grid(strip_thinking(outcome.content), w, palette)
    result = pixel.grade_grid(grid, w, h, palette, outline=a.get("outline", "K"),
                              symmetric=a.get("symmetric", True))
    artifacts = {}
    if grid:
        artifacts["png"] = pixel.render(pixel.normalize(grid, w, h), palette)
    return Grade(result.score, result.score >= a.get("pass_score", 70), result.summary(),
                 artifacts, {"raster_parts": result.parts})


@grader("canvas_grid")
def canvas_grid(task, outcome: Outcome) -> Grade:
    """The raster grader applied to what is on the canvas at the end (same rules as Suite B)."""
    a = task.grader_args
    w, h = int(a.get("width", 16)), int(a.get("height", 16))
    grid = outcome.mock_state.get("grid")
    palette = pixel.get_palette(a.get("palette"))
    result = pixel.grade_grid(grid, w, h, palette, outline=a.get("outline", "K"),
                              symmetric=a.get("symmetric", True), symmetry=a.get("symmetry", "color"))
    if a.get("motif") and grid:
        # The creature kit draws clean sprites by itself, so the rules alone barely separate artists.
        # Weights: rules 25, raster motif 35, features of the brief (parts chosen in build_creature) 40.
        motif = pixel.grade_motif(grid, w, h, a.get("type_colors"), outline=a.get("outline", "K"))
        feat = _creature_features(a.get("features"), outcome.tool_trace)
        if feat is None:  # no brief features, or drawn without build_creature: spread 100 over rules + motif
            wr, wm = 100 / 60 * 0.25, 100 / 60 * 0.70
            fparts, fnotes, fscore = {}, ([] if not a.get("features") else
                                          ["Merkmale nicht prüfbar (ohne build_creature gezeichnet)"]), 0.0
        else:
            wr, wm = 0.25, 0.70
            fscore, fnotes = feat
            fparts = {"Merkmale": fscore}
        parts = {**{k: v * wr for k, v in result.parts.items()}, **{k: v * wm for k, v in motif.parts.items()},
                 **fparts}
        score = result.score * wr + motif.score * wm + fscore
        result = pixel.RasterGrade(round(score, 1), parts, result.notes + motif.notes + fnotes)
    submitted = outcome.mock_state.get("submitted", False)
    nudges = outcome.mock_state.get("nudges") or 0
    details = (result.summary() + ("" if submitted else " · nicht mit submit_work abgegeben")
               + (f" · {nudges} Erinnerung(en) an submit_work" if nudges else ""))
    artifacts = {"png": pixel.render(pixel.normalize(grid, w, h), palette)} if grid else {}
    return Grade(result.score, submitted and result.score >= a.get("pass_score", 70), details, artifacts,
                 {"raster_parts": result.parts})


@grader("canvas_animation")
def canvas_animation(task, outcome: Outcome) -> Grade:
    """Sprite animation (Suite D): all frames on the canvas at the end, graded as a loop."""
    from atelier import animation

    a = task.grader_args
    w, h = int(a.get("width", 16)), int(a.get("height", 16))
    frames = outcome.mock_state.get("frames") or ([outcome.mock_state["grid"]] if outcome.mock_state.get("grid") else None)
    palette = pixel.get_palette(a.get("palette"))
    res = animation.grade(frames, w, h, palette, frames_wanted=int(a.get("frames", 4)),
                          outline=a.get("outline", "K"), symmetric=a.get("symmetric", False))
    submitted = outcome.mock_state.get("submitted", False)
    details = (", ".join(f"{k} {v:.0f}" for k, v in res["parts"].items())
               + (" · " + "; ".join(res["notes"]) if res["notes"] else "")
               + ("" if submitted else " · nicht mit submit_work abgegeben"))
    artifacts: dict[str, bytes] = {}
    if frames:
        shown = frames[: max(int(a.get("frames", 4)), 1)]
        artifacts["png"] = animation.sprite_sheet(shown, palette, w, h, gap=1)
        artifacts["gif"] = animation.gif(shown, palette, w, h)
    return Grade(res["score"], submitted and res["score"] >= a.get("pass_score", 70), details, artifacts,
                 {"anim_parts": res["parts"], "frame_diffs": res["diffs"], "frame_count": len(frames or [])})


@grader("scene3d")
def scene3d_grader(task, outcome: Outcome) -> Grade:
    """3D stage (Suite E): objects and relations from the brief, physics (nothing floats)."""
    from atelier import scene3d

    a = task.grader_args
    try:
        scene = scene3d.Scene.from_state(outcome.mock_state.get("scene") or [])
    except (scene3d.SceneError, KeyError, TypeError, ValueError) as exc:
        return Grade(0.0, False, f"Szene nicht lesbar: {exc}")
    res = scene3d.grade(scene, a)
    submitted = outcome.mock_state.get("submitted", False)
    details = (", ".join(f"{k} {v:.0f}" for k, v in res["parts"].items())
               + (" · " + "; ".join(res["notes"]) if res["notes"] else "")
               + ("" if submitted else " · nicht mit submit_work abgegeben"))
    artifacts = {"png": scene3d.render(scene)} if scene.shapes else {}
    return Grade(res["score"], submitted and res["score"] >= a.get("pass_score", 70), details, artifacts,
                 {"scene_parts": res["parts"], "shapes": len(scene.shapes)})


@grader("svg_design")
def svg_design(task, outcome: Outcome) -> Grade:
    """Vector design (Suite F): SVG from the answer, rendered and checked against the brief."""
    from atelier import vector

    a = task.grader_args
    svg = vector.extract_svg(strip_thinking(outcome.content))
    res = vector.grade(svg, a)
    details = (", ".join(f"{k} {v:.0f}" for k, v in res["parts"].items())
               + (" · " + "; ".join(res["notes"]) if res["notes"] else ""))
    artifacts = {"png": res["png"]} if res.get("png") else {}
    if svg:
        artifacts["svg"] = svg.encode()
    return Grade(res["score"], res["score"] >= a.get("pass_score", 70), details, artifacts,
                 {"svg_parts": res["parts"]})


def _creature_features(features: dict[str, list[str]] | None,
                       trace: list[dict[str, Any]]) -> tuple[float, list[str]] | None:
    """Score 0-40: share of the brief's features (e.g. ears=pointy, tail=flame) in the last
    build_creature call that drew. Keys are "part" (style/shape/size) or "part.key".
    None when the task lists no features or the artist never drew with build_creature."""
    if not features:
        return None
    from atelier.canvas import creature

    spec = None
    for call in trace:
        res = str((call.get("result") or {}).get("text", ""))
        if call.get("name") == "build_creature" and call.get("args_ok", True) \
                and isinstance(call.get("args"), dict) and '"error"' not in res:
            spec = call["args"]
    if spec is None:
        return None
    try:
        norm, _ = creature.normalize_spec(spec)
    except creature.SpecError:
        return None
    missing = []
    for name, allowed in features.items():
        part, _, key = name.partition(".")
        if not key:
            key = next((k for k in ("style", "shape", "size") if k in creature.DEFAULTS.get(part, {})), "style")
        if norm.get(part, {}).get(key) not in allowed:
            missing.append(f"{part}={'/'.join(allowed)}")
    score = 40.0 * (len(features) - len(missing)) / len(features)
    notes = [f"Auftrags-Merkmale fehlen: {', '.join(missing)}"] if missing else []
    return round(score, 1), notes


def extract_code(text: str, must_contain: str | None = None) -> str | None:
    text = strip_thinking(text)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    if must_contain:
        blocks = [b for b in blocks if must_contain in b] or blocks
    if not blocks:
        return text if must_contain and must_contain in text else None
    return max(blocks, key=len) if must_contain is None else blocks[-1]


@grader("python_tests")
def python_tests(task, outcome: Outcome) -> Grade:
    """Run hidden tests against the model's code in the sandbox. The model's own tests do not count."""
    from atelier import sandbox

    a = task.grader_args
    code = extract_code(outcome.content, a.get("must_contain"))
    if not code:
        return Grade(0, False, "kein Code gefunden")
    tests = (Path(task.path).parent / a["tests"]).read_text(encoding="utf-8")
    res = sandbox.run_python({"solution.py": code, "hidden_tests.py": tests}, "hidden_tests.py",
                             timeout_s=float(a.get("timeout_s", 60)))
    line = next((ln for ln in reversed(res.stdout.splitlines()) if ln.startswith("RESULT ")), None)
    if res.timed_out and not line:
        return Grade(0, False, "Tests liefen ins Zeitlimit (Deadlock?)")
    if not line:
        err = (res.stderr or res.stdout).strip().splitlines()[-1:] or ["?"]
        return Grade(0, False, f"Code nicht ausführbar: {err[0][:160]}")
    data = json.loads(line[7:])
    passed, total = data["passed"], data["total"]
    detail = f"{passed}/{total} Tests"
    if data.get("failures"):
        detail += " · " + "; ".join(data["failures"][:3])
    if not res.network_isolated:
        detail += " · Sandbox ohne Netzwerk-Trennung"
    return Grade(round(100.0 * passed / total, 1), passed == total, detail)


@grader("contains")
def contains(task, outcome: Outcome) -> Grade:
    text = strip_thinking(outcome.content)
    needed = task.grader_args["all"]  # each entry is a term, or a list of ways to write it
    hits = [n for n in needed if any(mentions(text, k) for k in (n if isinstance(n, list) else [n]))]
    ok = len(hits) == len(needed)
    return Grade(100.0 if ok else 0.0, ok,
                 "Fakt richtig wiedergegeben" if ok else f"gefunden {hits} von {needed}")


def get_grader(task) -> Callable[..., Grade]:
    name = task.grader
    if name.startswith("file:"):
        path = Path(task.path).parent / name[5:]
        spec = importlib.util.spec_from_file_location(f"atelier_user_grader_{path.stem}", path)
        if not spec or not spec.loader:
            raise ValueError(f"Prüfer {path} nicht ladbar")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.grade
    if name.startswith("tools."):
        from atelier.graders import tools  # noqa: F401  (registers tool graders)
    if name not in GRADERS:
        raise ValueError(f"Unbekannter Prüfer '{name}' in {task.id}")
    return GRADERS[name]
