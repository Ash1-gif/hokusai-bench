"""Bestiarium: a growing collection of original monsters, invented and drawn by local models.

Two roles, never loaded at the same time:
1. The inventor (a local model) writes a profile: name, type, animal it is based on, habitat, look,
   signature trait, colors and a short story. The type comes from the least filled types, and the
   inventor sees which names and animals already exist, so the collection keeps growing in new
   directions instead of repeating itself.
2. The artist (a local model) draws the profile on the Atelier canvas over MCP, exactly like the
   benchmark tasks. The canvas grader scores the picture.

Everything lives in one SQLite file (standard library) in the data folder. The monsters are
original creations; the prompt asks for no names or designs from existing games.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import os
import random
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Iterator

from atelier.config import data_dir

TYPES = ["Feuer", "Wasser", "Pflanze", "Elektro", "Eis", "Erde", "Stein", "Luft", "Gift", "Geist",
         "Metall", "Licht", "Schatten", "Kristall", "Traum"]
TYPES_EN = {"Feuer": "Fire", "Wasser": "Water", "Pflanze": "Plant", "Elektro": "Electric", "Eis": "Ice",
            "Erde": "Earth", "Stein": "Rock", "Luft": "Air", "Gift": "Poison", "Geist": "Ghost",
            "Metall": "Metal", "Licht": "Light", "Schatten": "Shadow", "Kristall": "Crystal", "Traum": "Dream"}
COLORS = {"B": "Blau", "L": "Hellblau", "C": "Cyan", "D": "Dunkelblau", "O": "Orange", "Y": "Gelb", "R": "Rot",
          "G": "Grün", "H": "Dunkelgrün", "N": "Braun", "P": "Lila", "A": "Grau", "S": "Rosa", "W": "Weiß"}
# Nudges for the inventor; it may pick something else.
ANIMALS = ["Fuchs", "Axolotl", "Igel", "Eule", "Qualle", "Schildkröte", "Otter", "Chamäleon", "Fledermaus",
           "Schnecke", "Krabbe", "Pinguin", "Maulwurf", "Libelle", "Seepferdchen", "Gecko", "Hase", "Rabe",
           "Tintenfisch", "Käfer", "Waschbär", "Frosch", "Faultier", "Pfau", "Kugelfisch", "Luchs", "Motte",
           "Gürteltier", "Kolibri", "Robbe", "Lama", "Skorpion", "Wal", "Panda", "Biene", "Hirsch", "Koi",
           "Dachs", "Mantarochen", "Nashornkäfer", "Kranich", "Erdmännchen", "Pilz", "Kaktus", "Laterne"]

BRIEF_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "minLength": 3, "maxLength": 16},
        "type": {"type": "string", "enum": TYPES},
        "animal": {"type": "string", "maxLength": 40},
        "habitat": {"type": "string", "maxLength": 80},
        "look": {"type": "string", "maxLength": 240},
        "signature": {"type": "string", "maxLength": 120},
        "main_color": {"type": "string", "enum": list(COLORS)},
        "accent_color": {"type": "string", "enum": list(COLORS)},
        "lore": {"type": "string", "maxLength": 400},
    },
    "required": ["name", "type", "animal", "habitat", "look", "signature", "main_color", "accent_color", "lore"],
    "additionalProperties": False,
}

INVENT_PROMPT = """Du erfindest ein neues Monster für ein eigenes Monster-Lexikon (Bestiarium).
Es muss ganz eigen sein: keine Namen, Figuren oder Designs aus bestehenden Spielen, Filmen oder Serien.

Vorgaben:
- Typ: {type}
- Idee für das Grundtier (darfst du abwandeln oder durch ein besseres ersetzen): {animal}
- Diese Namen gibt es schon, nicht wiederverwenden: {names}
- Diese Tier-Typ-Kombinationen gibt es schon, nicht wiederholen: {combos}

Beschreibe ein niedliches, gut zeichenbares Monster (32×32 Pixel, Kampf-Sprite-Stil):
- name: kurzer, einprägsamer Fantasiename (ein Wort)
- type: der Typ oben
- animal: auf welchem Tier oder Ding es beruht
- habitat: wo es lebt (ein kurzer Satz)
- look: wie es aussieht, nur sichtbare Merkmale (Körperform, Kopf, Ohren, Schwanz, Muster)
- signature: das eine Merkmal, an dem man es sofort erkennt
- main_color, accent_color: Palettenzeichen ({colors})
- lore: zwei kurze Sätze über sein Verhalten

Schreibe name, animal, habitat, look, signature und lore auf {language}.
Antworte nur mit dem JSON-Objekt."""

ARTIST_TASK = "canvas.monster_frei"  # prompt frame and grader come from this benchmark task


# -- database ------------------------------------------------------------------------------------

def db_path() -> Path:
    return data_dir() / "bestiarium.db"


def connect(path: Path | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(path or db_path())
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS monsters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        type TEXT NOT NULL, animal TEXT, habitat TEXT, look TEXT, signature TEXT,
        main_color TEXT, accent_color TEXT, lore TEXT,
        inventor TEXT, inventor_seed INTEGER, artist TEXT,
        created TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'invented',
        score REAL, passed INTEGER, grader_details TEXT, note TEXT, seconds REAL,
        grid TEXT, png BLOB, timeline TEXT)""")
    return con


def all_monsters(con: sqlite3.Connection, with_png: bool = True) -> list[dict[str, Any]]:
    cols = "*" if with_png else ("id, name, type, animal, habitat, look, signature, main_color, accent_color, lore, "
                                 "inventor, artist, created, status, score, passed, note, seconds")
    return [dict(r) for r in con.execute(f"SELECT {cols} FROM monsters ORDER BY id")]


# -- inventing -----------------------------------------------------------------------------------

def pick_type(con: sqlite3.Connection, rng: random.Random) -> str:
    """One of the least filled types, so the collection spreads over all of them."""
    counts = {t: 0 for t in TYPES}
    for row in con.execute("SELECT type, COUNT(*) FROM monsters GROUP BY type"):
        if row[0] in counts:
            counts[row[0]] = row[1]
    low = min(counts.values())
    return rng.choice([t for t, n in counts.items() if n == low])


def pick_animal(con: sqlite3.Connection, type_: str, rng: random.Random) -> str:
    used = {r[0].lower() for r in con.execute("SELECT animal FROM monsters WHERE type = ?", (type_,)) if r[0]}
    fresh = [a for a in ANIMALS if a.lower() not in used]
    return rng.choice(fresh or ANIMALS)


def invent_prompt(con: sqlite3.Connection, type_: str, animal: str) -> str:
    names = [r[0] for r in con.execute("SELECT name FROM monsters ORDER BY id DESC LIMIT 60")]
    combos = [f"{r[0]} ({r[1]})" for r in con.execute("SELECT animal, type FROM monsters ORDER BY id DESC LIMIT 40")]
    return INVENT_PROMPT.format(type=type_, animal=animal, names=", ".join(names) or "noch keine",
                                combos=", ".join(combos) or "noch keine",
                                colors=", ".join(f"{k} {v}" for k, v in COLORS.items()),
                                language="Englisch" if os.environ.get("ATELIER_LANG", "").startswith("en") else "Deutsch")


def parse_brief(text: str) -> dict[str, Any]:
    """The JSON object from the inventor's answer (also inside a code block or after thinking)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise ValueError("keine JSON-Antwort")
    data = json.loads(m.group(0))
    import jsonschema
    jsonschema.validate(data, BRIEF_SCHEMA)
    data["name"] = data["name"].strip().split()[0][:16]
    return data


def novelty_problem(con: sqlite3.Connection, brief: dict[str, Any]) -> str | None:
    if con.execute("SELECT 1 FROM monsters WHERE name = ?", (brief["name"],)).fetchone():
        return f"Name {brief['name']} gibt es schon"
    if con.execute("SELECT 1 FROM monsters WHERE lower(animal) = lower(?) AND type = ?",
                   (brief["animal"], brief["type"])).fetchone():
        return f"{brief['animal']} vom Typ {brief['type']} gibt es schon"
    return None


def invent(client: Any, con: sqlite3.Connection, rng: random.Random, json_schema: bool,
           tries: int = 4) -> tuple[dict[str, Any], int]:
    type_ = pick_type(con, rng)
    last = "unbekannt"
    for _ in range(tries):
        animal = pick_animal(con, type_, rng)
        seed = rng.randrange(1, 2**31)
        fmt = ({"type": "json_schema", "json_schema": {"name": "monster", "schema": BRIEF_SCHEMA, "strict": True}}
               if json_schema else None)
        comp = client.chat([{"role": "user", "content": invent_prompt(con, type_, animal)}], max_tokens=1200,
                           temperature=1.0, seed=seed, reasoning="off", response_format=fmt,
                           deadline=time.perf_counter() + 240)
        try:
            brief = parse_brief(comp.content)
        except ValueError as exc:
            last = str(exc)
            continue
        except Exception as exc:  # jsonschema.ValidationError
            last = getattr(exc, "message", str(exc))[:160]
            continue
        brief["type"] = type_  # the type is ours, for an even spread
        problem = novelty_problem(con, brief)
        if problem:
            last = problem
            continue
        return brief, seed
    raise ValueError(f"Kein neues Monster nach {tries} Versuchen ({last})")


def save_brief(con: sqlite3.Connection, brief: dict[str, Any], inventor: str, seed: int) -> int:
    cur = con.execute(
        "INSERT INTO monsters (name, type, animal, habitat, look, signature, main_color, accent_color, lore, "
        "inventor, inventor_seed, created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (brief["name"], brief["type"], brief["animal"], brief["habitat"], brief["look"], brief["signature"],
         brief["main_color"], brief["accent_color"], brief["lore"], inventor, seed,
         time.strftime("%Y-%m-%dT%H:%M:%S")))
    con.commit()
    return int(cur.lastrowid)


# -- drawing -------------------------------------------------------------------------------------

def artist_task(monster: dict[str, Any]) -> Any:
    """The free-monster benchmark task, with the inventor's profile as the brief."""
    from atelier.tasks import load_tasks

    base = next(t for t in load_tasks() if t.id == ARTIST_TASK)
    main, accent = monster["main_color"], monster["accent_color"]
    brief = (f"Auftrag: {monster['name']}, ein Monster vom Typ {monster['type']} (beruht auf: {monster['animal']}). "
             f"Aussehen: {monster['look']} Erkennungsmerkmal: {monster['signature']}. "
             f"Hauptfarbe {main} ({COLORS.get(main, main)}), Akzent {accent} ({COLORS.get(accent, accent)}).")
    prompt = re.sub(r"^Auftrag:.*$", brief, base.prompt, count=1, flags=re.M)
    args = {**base.grader_args, "type_colors": sorted({main, accent}),
            "jury": f"{monster['look']} (Typ {monster['type']})", "jury_uses_note": False}
    return dataclasses.replace(base, prompt=prompt, grader_args=args)


def draw(client: Any, monster: dict[str, Any], system_prompt: str, seed: int) -> dict[str, Any]:
    from atelier import duel
    from atelier.graders import Outcome, get_grader
    from atelier.mcp_bridge import run_mcp_task
    from atelier.tasks.builders import build_messages

    task = artist_task(monster)
    t0 = time.perf_counter()
    wall0 = time.time()
    with tempfile.TemporaryDirectory(prefix="atelier-bestiarium-") as wd:
        timeline = None
        try:
            loop, trace, grid = run_mcp_task(
                client, build_messages(task, system_prompt), task.tools, Path(wd), f"Bestiarium · {monster['name']}",
                palette="monster", size=32, max_steps=task.max_steps, max_tokens=task.max_tokens,
                temperature=0.8, seed=seed, reasoning="off", deadline=t0 + (task.timeout_s or 600))
        finally:
            timeline = duel.collect_timeline(Path(wd), wall0)
        submitted = (Path(wd) / "submitted.json").exists()
        note = ""
        if submitted:
            with contextlib.suppress(OSError, ValueError):
                note = json.loads((Path(wd) / "submitted.json").read_text(encoding="utf-8")).get("note", "")
    outcome = Outcome(content=loop.final.content if loop.final else "", tool_trace=trace,
                      final_turn_calls=loop.turn_calls,
                      mock_state={"grid": grid, "submitted": submitted, "stopped": loop.stopped, "nudges": loop.nudges})
    grade = get_grader(task)(task, outcome)
    return {"score": grade.score, "passed": grade.passed, "grader_details": grade.details, "grid": grid,
            "png": grade.artifacts.get("png"), "note": str(note)[:300], "timeline": timeline,
            "seconds": round(time.perf_counter() - t0, 1)}


def save_drawing(con: sqlite3.Connection, monster_id: int, artist: str, res: dict[str, Any]) -> None:
    con.execute("UPDATE monsters SET artist=?, status=?, score=?, passed=?, grader_details=?, note=?, seconds=?, "
                "grid=?, png=?, timeline=? WHERE id=?",
                (artist, "drawn" if res.get("png") else "failed", res["score"], int(bool(res["passed"])),
                 res["grader_details"], res["note"], res["seconds"], json.dumps(res["grid"]),
                 res.get("png"), json.dumps(res["timeline"]) if res.get("timeline") else None, monster_id))
    con.commit()


# -- serving a model (never two at once) ---------------------------------------------------------

@contextlib.contextmanager
def serve(artist: Any, cfg: dict[str, Any], profile: dict[str, Any], log_dir: Path) -> Iterator[Any]:
    from atelier import tuning
    from atelier.client import ChatClient
    from atelier.server import ServerError, start_with_ctx_fallback

    if artist.kind != "gguf":
        yield ChatClient(artist.base_url, model=artist.model_id, timeout_s=600)
        return
    llama = profile.get("llama_cpp") or {}
    if not llama.get("server"):
        raise ServerError("llama-server nicht gefunden (bench llama install)")
    key = tuning.model_key(artist.gguf, llama, profile["device_profile_hash"])
    tuned = tuning.TuningStore().get(key) or tuning.default_flags(artist.gguf)
    log_dir.mkdir(parents=True, exist_ok=True)
    srv, _ = start_with_ctx_fallback(llama["server"], artist.gguf, cfg, tuned, False,
                                     log_dir / f"bestiarium-{artist.name}.log")
    try:
        yield ChatClient(srv.base_url, srv.api_key, timeout_s=600)
    finally:
        srv.stop()


def discover(cfg: dict[str, Any], profile: dict[str, Any], inventor: Any, artist: Any, count: int,
             emit: Callable[[dict[str, Any]], None], seed: int | None = None) -> list[int]:
    """Invent `count` monsters with one model, then draw them with the other (or the same)."""
    from atelier import capabilities as capmod
    from atelier.client import ChatError

    rng = random.Random(seed)
    con = connect()
    log_dir = data_dir() / "logs"
    ids: list[int] = []

    def invent_all(client: Any) -> None:
        caps = capmod.CapabilityCache().get(inventor.cache_key) or {}
        for i in range(count):
            emit({"event": "bestiarium", "phase": "invent", "index": i, "count": count, "model": inventor.name})
            try:
                brief, s = invent(client, con, rng, json_schema=bool(caps.get("json_schema", True)))
            except (ValueError, OSError, ChatError) as exc:
                emit({"event": "bestiarium", "phase": "invent_failed", "index": i, "message": str(exc)})
                continue
            mid = save_brief(con, brief, inventor.name, s)
            ids.append(mid)
            emit({"event": "bestiarium", "phase": "invented", "index": i, "id": mid, "name": brief["name"],
                  "type": brief["type"], "lore": brief["lore"]})

    def draw_all(client: Any) -> None:
        for i, mid in enumerate(ids):
            monster = dict(con.execute("SELECT * FROM monsters WHERE id = ?", (mid,)).fetchone())
            emit({"event": "bestiarium", "phase": "draw", "index": i, "count": len(ids), "id": mid,
                  "name": monster["name"], "model": artist.name})
            try:
                res = draw(client, monster, cfg["protocol"]["system_prompt"], rng.randrange(1, 2**31))
            except (TimeoutError, OSError, ValueError, ChatError) as exc:
                con.execute("UPDATE monsters SET artist=?, status='failed', grader_details=? WHERE id=?",
                            (artist.name, str(exc)[:200], mid))
                con.commit()
                emit({"event": "bestiarium", "phase": "draw_failed", "id": mid, "message": str(exc)[:200]})
                continue
            save_drawing(con, mid, artist.name, res)
            emit({"event": "bestiarium", "phase": "drawn", "id": mid, "name": monster["name"],
                  "score": res["score"], "seconds": res["seconds"]})

    same = inventor.name == artist.name
    emit({"event": "bestiarium", "phase": "load", "role": "inventor", "model": inventor.name})
    with serve(inventor, cfg, profile, log_dir) as client:
        invent_all(client)
        if same and ids:
            draw_all(client)
    if not same and ids:  # the inventor is unloaded first: never two models at once
        emit({"event": "bestiarium", "phase": "load", "role": "artist", "model": artist.name})
        with serve(artist, cfg, profile, log_dir) as client:
            draw_all(client)
    return ids
    emit({"event": "bestiarium", "phase": "load", "role": "artist", "model": artist.name})
    with serve(artist, cfg, profile, log_dir) as client:
        for i, mid in enumerate(ids):
            monster = dict(con.execute("SELECT * FROM monsters WHERE id = ?", (mid,)).fetchone())
            emit({"event": "bestiarium", "phase": "draw", "index": i, "count": len(ids), "id": mid,
                  "name": monster["name"], "model": artist.name})
            try:
                res = draw(client, monster, cfg["protocol"]["system_prompt"], rng.randrange(1, 2**31))
            except (TimeoutError, OSError, ValueError, ChatError) as exc:
                con.execute("UPDATE monsters SET artist=?, status='failed', grader_details=? WHERE id=?",
                            (artist.name, str(exc)[:200], mid))
                con.commit()
                emit({"event": "bestiarium", "phase": "draw_failed", "id": mid, "message": str(exc)[:200]})
                continue
            save_drawing(con, mid, artist.name, res)
            emit({"event": "bestiarium", "phase": "drawn", "id": mid, "name": monster["name"],
                  "score": res["score"], "seconds": res["seconds"]})
    return ids


def as_json(m: dict[str, Any]) -> dict[str, Any]:
    """For the app: picture as data URI, no grid or timeline blobs."""
    import base64
    out = {k: v for k, v in m.items() if k not in ("png", "grid", "timeline")}
    out["type_en"] = TYPES_EN.get(m["type"], m["type"])
    out["img"] = "data:image/png;base64," + base64.b64encode(m["png"]).decode() if m.get("png") else None
    out["has_timeline"] = bool(m.get("timeline"))
    return out
