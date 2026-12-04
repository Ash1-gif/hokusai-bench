"""Jury: a local vision model looks at each finished sprite and rates how well it shows the asked motif.

The raster grader can only count pixels (colors, symmetry, outline). Whether a sprite looks like a
"fire fox" needs eyes. The jury is an automatic estimate, not a measurement: it is stored apart from
runs.jsonl (jury.jsonl), shown as "Jury-Schätzung" in the report, and marked when a model judges
its own work.

The jury model is loaded only after all artists are done (never two models at once).
"""

from __future__ import annotations

import io
import json
import os
import time
from pathlib import Path
from typing import Any

from PIL import Image
from rich.console import Console

from atelier.client import ChatClient, ChatError
from atelier.server import ServerError, start_with_ctx_fallback
from atelier.summary import load_rows
from atelier.tasks.builders import image_message

JURY_VERSION = 2  # 2: smooth scaling of the sprite (was hard pixel blocks)
JURY_FILE = "jury.jsonl"

# What the jury is told about the picture, per suite (D pixel art, E 3D scene, F vector design).
KINDS = {
    "D": ("einem Pixel-Art-Wettbewerb für ein Monster-Sammelspiel",
          "Das Bild ist ein kleines Pixel-Sprite (32×32), weich vergrößert, auf hellem Grund."),
    "E": ("einem 3D-Modellier-Wettbewerb",
          "Das Bild zeigt eine einfache 3D-Szene aus Grundformen (Quader, Kugeln, Zylinder, Kegel), "
          "isometrisch von vorne rechts gesehen, auf einem Gitter-Boden."),
    "F": ("einem Grafikdesign-Wettbewerb (Icons und Logos)",
          "Das Bild ist eine Vektorgrafik (SVG), gerendert auf weißem Grund."),
}

PROMPT = """Du bist Jury bei {contest}.
Der Künstler sollte gestalten: {subject}.
{picture}

Beschreibe zuerst nüchtern, was du siehst, ohne an den Auftrag zu denken. Bewerte dann streng:
- erkennbar: Würde jemand ohne den Auftrag zu kennen das verlangte Motiv erkennen?
- punkte von 0 bis 10: 0 = kein Bezug zum Auftrag, 3 = nur Farbe oder grobe Form passt,
  5 = Motiv grob erkennbar, 8 = klar erkennbar und ordentlich gestaltet, 10 = sofort erkennbar und richtig gut.
Antworte nur mit JSON."""

SCHEMA = {
    "type": "object",
    "properties": {
        "beschreibung": {"type": "string"},
        "erkennbar": {"type": "boolean"},
        "punkte": {"type": "integer", "minimum": 0, "maximum": 10},
        "begruendung": {"type": "string"},
    },
    "required": ["beschreibung", "erkennbar", "punkte", "begruendung"],
}


def load_verdicts(run_dir: Path, jury_model: str | None = None) -> dict[str, dict[str, Any]]:
    """attempt_key -> newest successful verdict of the current jury version (optionally of one jury).
    Without a jury given, a cloud jury is preferred over a local one."""
    path = run_dir / JURY_FILE
    out: dict[str, dict[str, Any]] = {}
    if path.exists():
        for v in load_rows(path):
            if v.get("jury_version") != JURY_VERSION or v.get("status") != "ok":
                continue
            if jury_model and v.get("jury_model") != jury_model:
                continue
            old = out.get(v["attempt_key"])
            if old and old.get("cloud") and not v.get("cloud"):
                continue
            out[v["attempt_key"]] = v
    return out


def pending(run_dir: Path, tasks: dict[str, Any], jury_model: str | None = None) -> list[dict[str, Any]]:
    """Rows with a sprite whose task asks for a jury and that have no verdict of this jury yet."""
    done = load_verdicts(run_dir, jury_model)
    rows = load_rows(run_dir / "runs.jsonl") if (run_dir / "runs.jsonl").exists() else []
    out = []
    for r in rows:
        t = tasks.get(r.get("task_id"))
        if not t or not t.grader_args.get("jury") or not r.get("artifact"):
            continue
        if r.get("task_version") != t.version or r["attempt_key"] in done:
            continue
        if (run_dir / r["artifact"]).exists():
            out.append(r)
    return out


def _sprite_for_jury(path: Path | bytes) -> bytes:
    """Scale up smoothly to about 384 px on a light background. Hard 12x pixel blocks confused the
    vision model (a clear owl sprite was named "bear, fox"); a smooth scale lets it see the shapes.
    Measured on 10 sprites: the asked animal was among the model's top three for 5 instead of 1
    (docs/bestiarium.md). Changing this changes the verdicts, hence JURY_VERSION 2."""
    im = Image.open(io.BytesIO(path) if isinstance(path, bytes) else path).convert("RGBA")
    scale = max(1, 384 // max(im.size))
    big = im.resize((im.width * scale, im.height * scale), Image.LANCZOS)
    pad = max(16, big.width // 12)
    bg = Image.new("RGBA", (big.width + 2 * pad, big.height + 2 * pad), (240, 236, 226, 255))
    bg.paste(big, (pad, pad), big)
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def subject_of(task: Any, row: dict[str, Any]) -> str:
    subject = task.grader_args["jury"]
    note = (row.get("submitted_note") or "").strip()
    if note and task.grader_args.get("jury_uses_note"):
        subject += f". Der Künstler beschreibt sein Werk so: „{note[:300]}“"
    return subject


def judge_image(client: ChatClient, png: Path | bytes, subject: str, suite: str = "D", seed: int = 42) -> dict[str, Any]:
    """One verdict: status ok with punkte (0–10), erkennbar, beschreibung, begruendung; or status error."""
    contest, picture = KINDS.get(suite, KINDS["D"])
    msg = image_message(PROMPT.format(contest=contest, subject=subject, picture=picture), _sprite_for_jury(png))
    try:
        comp = client.chat([msg], max_tokens=700, temperature=0.0, seed=seed, reasoning="off",
                           response_format={"type": "json_schema", "json_schema": {"name": "jury", "schema": SCHEMA}})
        data = json.loads(comp.content)
        pts = max(0, min(10, int(data["punkte"])))
        return {"status": "ok", "punkte": pts, "score": pts * 10.0, "erkennbar": bool(data["erkennbar"]),
                "beschreibung": str(data["beschreibung"])[:600], "begruendung": str(data["begruendung"])[:600]}
    except (ChatError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return {"status": "error", "error": str(exc)[:300]}


def judge_all(client: ChatClient, run_dir: Path, rows: list[dict[str, Any]], tasks: dict[str, Any],
              jury_model: str, console: Console, seed: int = 42) -> int:
    n = 0
    with (run_dir / JURY_FILE).open("a", encoding="utf-8") as fh:
        for i, r in enumerate(rows):
            if os.environ.get("ATELIER_PROGRESS") == "1":
                print(json.dumps({"event": "run_progress", "phase": "jury", "done": i, "total": len(rows),
                                  "model": r["model"], "task": r["task_id"]}), flush=True)
            from atelier import live

            live.state("jury", f"picture jury · {r['model']} · {r['task_id']}", i, len(rows), session=run_dir.name)
            task = tasks[r["task_id"]]
            t0 = time.perf_counter()
            verdict: dict[str, Any] = {
                "attempt_key": r["attempt_key"], "model": r["model"], "task_id": r["task_id"],
                "task_version": r["task_version"], "jury_model": jury_model, "jury_version": JURY_VERSION,
                "self_judged": r["model"] == jury_model, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            verdict.update(judge_image(client, (run_dir / r["artifact"]).with_suffix(".png"),
                                       subject_of(task, r), task.suite, seed))
            verdict["seconds"] = round(time.perf_counter() - t0, 1)
            fh.write(json.dumps(verdict, ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
            shown = (f"{verdict['punkte']}/10{' · erkennbar' if verdict.get('erkennbar') else ''}"
                     if verdict["status"] == "ok" else "Fehler")
            own = " (eigenes Werk)" if verdict["self_judged"] else ""
            console.print(f"  Jury · {r['model']} · {r['task_id']}: {shown}{own}")
    return n


def run_jury(run_dir: Path, cfg: dict, profile: dict, tasks: dict[str, Any], console: Console,
             model_name: str | None = None, ignore_ram: bool = False) -> int:
    """Load the jury model (local GGUF with image encoder) and judge all pending sprites."""
    from atelier import tuning
    from atelier.detect import system
    from atelier.runner import ram_need_mb

    rows = pending(run_dir, tasks)
    if not rows:
        return 0
    artist = pick_jury(cfg, profile, console, model_name)
    if artist is None:
        return 0
    llama = profile.get("llama_cpp") or {}
    need = ram_need_mb(artist.gguf, True, cfg)
    from atelier.models import dedicated_vram_mb

    avail = (system.mem_available_mb() or 0) + dedicated_vram_mb()
    if avail and need > avail and not ignore_ram:
        console.print(f"[yellow]Jury übersprungen: {avail / 1024:.1f} GB RAM frei, {artist.name} braucht etwa "
                      f"{need / 1024:.1f} GB. Später mit: bench jury {run_dir}[/]")
        return 0
    console.rule(f"[bold]Jury: {artist.name}[/]")
    key = tuning.model_key(artist.gguf, llama, profile["device_profile_hash"])
    tuned = tuning.TuningStore().get(key) or tuning.default_flags(artist.gguf)
    try:
        srv, _ = start_with_ctx_fallback(llama["server"], artist.gguf, cfg, tuned, True,
                                         run_dir / "logs" / f"jury-{artist.name}.log", 8192)
    except ServerError as exc:
        console.print(f"[red]Jury: Server-Start fehlgeschlagen[/]\n{exc}")
        return 0
    try:
        client = ChatClient(srv.base_url, srv.api_key, timeout_s=180)
        return judge_all(client, run_dir, rows, tasks, artist.name, console, cfg["protocol"]["seed"])
    finally:
        srv.stop()


def pick_jury(cfg: dict, profile: dict, console: Console, model_name: str | None = None) -> Any:
    """The configured jury model, or the largest local vision model that fits into free RAM."""
    from atelier.detect import system
    from atelier.runner import artists_from_profile, filter_artists, ram_need_mb

    name = model_name or cfg.get("jury", {}).get("model", "jury-qwen3-vl-8b")
    found = [a for a in filter_artists(artists_from_profile(profile), name) if a.kind == "gguf"]
    artist = next((a for a in found if a.gguf.get("mmproj")), None)
    from atelier.models import dedicated_vram_mb

    avail_mb = (system.mem_available_mb() or 0) + dedicated_vram_mb()
    too_big = artist is not None and avail_mb and ram_need_mb(artist.gguf, True, cfg) > avail_mb
    if (artist is None or too_big) and not model_name:
        # The configured jury is missing or does not fit right now: take the largest local vision
        # model that fits into the free RAM (the artists are already unloaded).
        vision = [a for a in artists_from_profile(profile) if a.kind == "gguf" and a.gguf.get("mmproj")
                  and (not avail_mb or ram_need_mb(a.gguf, True, cfg) <= avail_mb)]
        fallback = max(vision, key=lambda a: a.gguf["file_size"], default=None)
        if fallback:
            console.print(f"[dim]Jury „{name}“ {'passt gerade nicht' if too_big else 'nicht gefunden'}, "
                          f"nehme {fallback.name}.[/]")
            artist = fallback
    if artist is None:
        console.print(f"[yellow]Jury übersprungen: kein lokales Bildmodell (GGUF mit mmproj) gefunden.[/]")
    return artist


# -- Cloud jury through a BYOA agent (Codex CLI) -------------------------------------------------
# Optional and never in --offline mode: the sprite and the task text leave the machine. The agent
# uses its own login; Atelier never reads or stores its credentials.

def judge_with_codex(run_dir: Path, rows: list[dict[str, Any]], tasks: dict[str, Any], model: str | None,
                     console: Console, timeout_s: int = 300) -> int:
    import shutil
    import subprocess
    import tempfile

    exe = shutil.which("codex")
    if not exe:
        console.print("[red]Codex CLI nicht gefunden.[/]")
        return 0
    schema = dict(SCHEMA, additionalProperties=False)
    label = f"codex:{model or 'Standardmodell'}"
    n = 0
    with tempfile.TemporaryDirectory(prefix="atelier-jury-") as td, \
            (run_dir / JURY_FILE).open("a", encoding="utf-8") as fh:
        tmp = Path(td)
        (tmp / "schema.json").write_text(json.dumps(schema), encoding="utf-8")
        for r in rows:
            task = tasks[r["task_id"]]
            img = tmp / "werk.png"
            img.write_bytes(_sprite_for_jury(run_dir / r["artifact"]))
            out_file = tmp / "antwort.json"
            out_file.unlink(missing_ok=True)
            cmd = [exe, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-C", str(tmp),
                   "--color", "never", "-i", str(img), "--output-schema", str(tmp / "schema.json"),
                   "-o", str(out_file)]
            if model:
                cmd += ["-m", model]
            contest, picture = KINDS.get(task.suite, KINDS["D"])
            cmd.append(PROMPT.format(contest=contest, subject=subject_of(task, r), picture=picture)
                       + "\nDas Bild ist angehängt (werk.png). "
                       "Benutze keine Werkzeuge, schau nur das Bild an.")
            t0 = time.perf_counter()
            verdict: dict[str, Any] = {
                "attempt_key": r["attempt_key"], "model": r["model"], "task_id": r["task_id"],
                "task_version": r["task_version"], "jury_model": label, "jury_version": JURY_VERSION,
                "self_judged": False, "cloud": True, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            try:
                proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace", timeout=timeout_s)
                if proc.returncode != 0 or not out_file.exists():
                    raise ValueError(f"codex exit {proc.returncode}: {(proc.stderr or proc.stdout)[-300:]}")
                data = json.loads(out_file.read_text(encoding="utf-8"))
                pts = max(0, min(10, int(data["punkte"])))
                verdict.update(status="ok", punkte=pts, score=pts * 10.0, erkennbar=bool(data["erkennbar"]),
                               beschreibung=str(data["beschreibung"])[:600],
                               begruendung=str(data["begruendung"])[:600])
            except (subprocess.TimeoutExpired, ValueError, KeyError, TypeError, OSError) as exc:
                verdict.update(status="error", error=str(exc)[:300])
            verdict["seconds"] = round(time.perf_counter() - t0, 1)
            fh.write(json.dumps(verdict, ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
            shown = f"{verdict['punkte']}/10" if verdict["status"] == "ok" else f"Fehler: {verdict['error'][:120]}"
            console.print(f"  Jury ({label}) · {r['model']} · {r['task_id']}: {shown}")
    return n
