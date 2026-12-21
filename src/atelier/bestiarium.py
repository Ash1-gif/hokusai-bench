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
import io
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

Beschreibe ein niedliches, gut zeichenbares Monster ({size}×{size} Pixel, Kampf-Sprite-Stil):
- name: kurzer, einprägsamer Fantasiename (ein Wort)
- type: der Typ oben
- animal: auf welchem Tier oder Ding es beruht
- habitat: wo es lebt (ein kurzer Satz)
- look: wie es aussieht, nur große Merkmale, die man auf {size}×{size} Pixeln sieht: Körperform, Augen, Ohren,
  Schnabel oder Schnauze, Flügel, Schwanz, Hörner, Panzer, grobe Muster (Flecken, Streifen).
  Keine Texturen und Feinheiten (Fell, Schuppen, Glanz, Schimmer, durchsichtig, Spiralen im Fell).
  Die typischen Merkmale des Grundtiers müssen drin sein (Eule: große runde Augen, Schnabel, Federohren).
  Nur Körperteile, die das Grundtier wirklich hat: Säugetiere haben keinen Schnabel, keine Federn und keine
  Flügel (außer der Fledermaus), Insekten keinen Schnabel. Typ-Merkmale (Flammen, Blitze, Kristalle) sind erlaubt.
- signature: das eine große Merkmal, an dem man es sofort erkennt (ein Körperteil, keine Eigenschaft)
- main_color, accent_color: Palettenzeichen ({colors}). main_color ist die Farbe, die in look den
  größten Teil des Körpers bedeckt; beide Farben müssen zu look passen.
- lore: zwei kurze Sätze über sein Verhalten

Schreibe name, animal, habitat, look, signature und lore auf {language}.
Antworte nur mit dem JSON-Objekt."""

ARTIST_TASK = "canvas.monster_frei"
# The bestiary draws on 48x48: at 32x32 the 8B vision jury picked none of five hand-built mammals blind
# (deer, armadillo, sloth, mole, otter); at 48x48 with the mammal parts it picks 20 of 25 (docs/bestiarium.md).
# The benchmark tasks stay at 32x32.
SIZE = 48
# Parts added for the bestiary (the benchmark prompts list the older catalog; the tool knows all).
EXTRA_PARTS = """   Weitere Teile:
   - body.shape: ghost (runder Kopf, unten ein Geister-Schweif) · snout: beak (Schnabel, Vogel, Eule)
   - arms: big_wings (große Federflügel, Vogel, Fledermaus, Motte) · tail: feather (Federfächer), long (Echse, Ratte)
   - crest: feathers (Federohren wie bei der Eule), antennae (Fühler, Insekt, Schnecke), crystals_back (Kristalle)
   - pattern: mask (Augenmaske, Waschbär) · extra: shell (Schneckenhaus auf dem Rücken), halo (Lichtring über dem Kopf)
   - eyes: owl (große runde Eulenaugen) · pattern: facial_disc (heller Gesichtsschleier), chevrons (Brustfedern)
   - arms: folded_wings (angelegte Flügel, sitzender Vogel) · snout: needle (langer dünner Schnabel, Kolibri),
     nose (große runde Nase, Maulwurf, Schwein)
   - crest: antlers (Geweih, Hirsch) · arms: long_arms (lange Hängearme, Faultier), claws (Grabkrallen, Maulwurf)
   - pattern: bands (Panzerbänder, Gürteltier), whiskers (Schnurrhaare, Otter, Katze, Maus)
   - snout: pointed (lange spitze Schnauze, Gürteltier, Maulwurf, Spitzmaus)
   - extra: branch (Ast oben, lange Arme halten sich daran fest, Faultier), mound (Erdhügel, Maulwurf schaut heraus)
   Zeige das Grundtier deutlich: ein Vogel braucht Schnabel und Flügel, eine Eule eyes owl, crest feathers und
   snout beak, ein Insekt Fühler, eine Schnecke das Haus.
   Säugetiere: Hirsch crest antlers; Faultier arms long_arms mit extra branch und eyes sleepy; Maulwurf snout
   pointed, arms claws und extra mound; Gürteltier pattern bands, snout pointed und ears round (spitze Ohren
   wirken wie eine Katze); Otter ears round, snout small, pattern whiskers und tail long."""
DETAIL_STEP = """   Danach darfst du Details ergänzen, die der Baukasten nicht hat: ellipse, line oder draw_pixels mit
   wenigen Pixeln (x, y von 0 bis {last}). Übermale dabei nicht das Gesicht. Wenn ein Detail misslingt, rufe
   build_creature erneut auf, das setzt das Bild zurück."""
DETAIL_TOOLS = ["ellipse", "line", "draw_pixels", "get_pixel_map"]
JURY_COLUMNS = {"jury_model": "TEXT", "jury_points": "INTEGER", "jury_recognizable": "INTEGER",
                "jury_seen": "TEXT", "jury_reason": "TEXT",
                # redraw after jury feedback: how many retries, and the jury points of the first picture
                "retries": "INTEGER", "first_jury_points": "INTEGER", "jury_version": "INTEGER"}
RETRY_BELOW = 5  # jury points below this get one more try with the jury's verdict as feedback  # prompt frame and grader come from this benchmark task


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
    have = {r[1] for r in con.execute("PRAGMA table_info(monsters)")}
    for col, typ in JURY_COLUMNS.items():  # added later: older files get the columns on first open
        if col not in have:
            con.execute(f"ALTER TABLE monsters ADD COLUMN {col} {typ}")
    return con


def all_monsters(con: sqlite3.Connection, with_png: bool = True) -> list[dict[str, Any]]:
    cols = "*" if with_png else ("id, name, type, animal, habitat, look, signature, main_color, accent_color, lore, "
                                 "inventor, artist, created, status, score, passed, note, seconds, " + ", ".join(JURY_COLUMNS))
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
    return INVENT_PROMPT.format(size=SIZE, type=type_, animal=animal, names=", ".join(names) or "noch keine",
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


# Color words in a profile text -> palette chars (German and English). Families: a text that says
# "hellblau" is fine with any blue. Word starts only, so "Brot" is no "rot".
COLOR_WORDS = [
    (r"hellblau|light blue|himmelblau", "L", "BLCD"), (r"dunkelblau|dark blue|navy|nachtblau", "D", "BLCD"),
    (r"türkis|cyan|aqua|tuerkis", "C", "BLCD"), (r"blau|blue", "B", "BLCD"),
    (r"dunkelgrün|dark green|moosgrün|smaragd|emerald", "H", "GH"), (r"grün|green", "G", "GH"),
    (r"weiß|weiss|white|schneeweiß", "W", "W"), (r"silb|silver|grau|grey|gray|metall", "A", "AW"),
    (r"orange", "O", "OYR"), (r"gelb|yellow|gold", "Y", "YO"), (r"rot\b|rote|roten|roter|red|scharlach|purpur", "R", "RS"),
    (r"braun|brown", "N", "N"), (r"lila|violett|purple|violet", "P", "P"), (r"rosa|pink", "S", "SR"),
]


def color_fix(brief: dict[str, Any]) -> str | None:
    """The inventor sometimes writes "white feathers" and picks blue as the main color; the artist then
    follows the color and the jury marks the picture down. If the look names colors and neither picked
    color is of a named family, the main color becomes the first named one. Returns a note, or None."""
    text = f"{brief.get('look', '')} {brief.get('signature', '')}".lower()
    named: list[tuple[int, str, str]] = []
    for pat, char, family in COLOR_WORDS:
        for m in re.finditer(r"\b(?:" + pat + ")", text):
            named.append((m.start(), char, family))
    if not named:
        return None
    named.sort()
    families = "".join(f for _, _, f in named)
    if brief["main_color"] in families or brief["accent_color"] in families:
        return None
    old = brief["main_color"]
    brief["main_color"] = named[0][1]
    return f"Hauptfarbe {old} passte nicht zum Aussehen, jetzt {brief['main_color']}"


# Body parts an animal does not have. A raccoon with a beak and wings (seen in a real gptoss run) cannot be
# recognized as a raccoon by anyone; such profiles are invented again.
MAMMALS = {"fuchs", "igel", "otter", "fledermaus", "maulwurf", "hase", "waschbär", "faultier", "luchs", "gürteltier",
           "robbe", "lama", "wal", "panda", "hirsch", "dachs", "erdmännchen"}
INSECTS = {"libelle", "käfer", "motte", "biene", "nashornkäfer"}
FOREIGN_PARTS = {"Schnabel": r"schnabel|\bbeak", "Federn": r"feder|feather", "Flügel": r"flügel|\bwings?\b"}


def foreign_parts(brief: dict[str, Any]) -> list[str]:
    """Parts in look/signature that the base animal does not have (only for known mammals and insects)."""
    animal = str(brief.get("animal", "")).strip().lower()
    if animal in MAMMALS:
        banned = ["Schnabel", "Federn"] + ([] if animal == "fledermaus" else ["Flügel"])
    elif animal in INSECTS:
        banned = ["Schnabel", "Federn"]
    else:
        return []
    text = f"{brief.get('look', '')} {brief.get('signature', '')}".lower()
    return [part for part in banned if re.search(FOREIGN_PARTS[part], text)]


def novelty_problem(con: sqlite3.Connection, brief: dict[str, Any]) -> str | None:
    if con.execute("SELECT 1 FROM monsters WHERE name = ?", (brief["name"],)).fetchone():
        return f"Name {brief['name']} gibt es schon"
    if con.execute("SELECT 1 FROM monsters WHERE lower(animal) = lower(?) AND type = ?",
                   (brief["animal"], brief["type"])).fetchone():
        return f"{brief['animal']} vom Typ {brief['type']} gibt es schon"
    if foreign := foreign_parts(brief):
        return f"{brief['animal']} mit {', '.join(foreign)}: das hat das Tier nicht"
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
        color_fix(brief)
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

def feedback_text(verdict: dict[str, Any]) -> str:
    return (f"\n\nZweiter Versuch. Eine Bild-Jury hat dein erstes Bild bewertet: {verdict['points']}/10, "
            f"{'erkennbar' if verdict.get('recognizable') else 'nicht erkennbar'}.\n"
            f"Sie sah: {verdict.get('seen', '')[:400]}\nUrteil: {verdict.get('reason', '')[:400]}\n"
            "Zeichne das Monster neu. Wähle Teile, die Tier und Erkennungsmerkmal deutlich zeigen "
            "(z. B. Flügel, Schnabel, Schale, Fühler), und ergänze fehlende Merkmale mit Formen-Werkzeugen.")


def artist_task(monster: dict[str, Any], feedback: dict[str, Any] | None = None) -> Any:
    """The free-monster benchmark task, with the inventor's profile as the brief."""
    from atelier.tasks import load_tasks

    base = next(t for t in load_tasks() if t.id == ARTIST_TASK)
    main, accent = monster["main_color"], monster["accent_color"]
    brief = (f"Auftrag: {monster['name']}, ein Monster vom Typ {monster['type']} (beruht auf: {monster['animal']}). "
             f"Aussehen: {monster['look']} Erkennungsmerkmal: {monster['signature']}. "
             f"Hauptfarbe {main} ({COLORS.get(main, main)}), Akzent {accent} ({COLORS.get(accent, accent)}).")
    prompt = re.sub(r"^Auftrag:.*$", brief, base.prompt, count=1, flags=re.M)
    prompt = prompt.replace("Farben sind Palettenzeichen:", EXTRA_PARTS + "\n   Farben sind Palettenzeichen:", 1)
    prompt = prompt.replace("2. Prüfe die Antwort (teile)",
                            DETAIL_STEP.format(last=SIZE - 1) + "\n2. Prüfe die Antwort (teile)", 1)
    prompt = prompt.replace("32×32", f"{SIZE}×{SIZE}")
    args = {**base.grader_args, "width": SIZE, "height": SIZE, "type_colors": sorted({main, accent}),
            "jury": f"{monster['look']} (Typ {monster['type']})", "jury_uses_note": False}
    if feedback:
        prompt += feedback_text(feedback)
    tools = base.tools + [t for t in DETAIL_TOOLS if t not in base.tools]
    return dataclasses.replace(base, prompt=prompt, grader_args=args, tools=tools)


def draw(client: Any, monster: dict[str, Any], system_prompt: str, seed: int,
         feedback: dict[str, Any] | None = None) -> dict[str, Any]:
    from atelier import duel
    from atelier.graders import Outcome, get_grader
    from atelier.mcp_bridge import run_mcp_task
    from atelier.tasks.builders import build_messages

    task = artist_task(monster, feedback)
    t0 = time.perf_counter()
    wall0 = time.time()
    with tempfile.TemporaryDirectory(prefix="atelier-bestiarium-") as wd:
        timeline = None
        try:
            loop, trace, grid = run_mcp_task(
                client, build_messages(task, system_prompt), task.tools, Path(wd), f"Bestiarium · {monster['name']}",
                palette="monster", size=SIZE, max_steps=task.max_steps, max_tokens=task.max_tokens,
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
def serve(artist: Any, cfg: dict[str, Any], profile: dict[str, Any], log_dir: Path,
          vision: bool = False) -> Iterator[Any]:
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
    srv, _ = start_with_ctx_fallback(llama["server"], artist.gguf, cfg, tuned, vision,
                                     log_dir / f"bestiarium-{artist.name}.log")
    try:
        yield ChatClient(srv.base_url, srv.api_key, timeout_s=600)
    finally:
        srv.stop()


# Bestiary jury: a checklist instead of a free 0-10 grade. The free grade marked a 32x32 sprite down for
# details no sprite can show ("no poisonous blossoms"), even when its own description matched the profile.
# First the jury picks the animal blind from six (the right one and five others, no profile), and the
# code checks the pick: the small vision model agreed to "snail" after guessing "dragon, turtle, snake"
# when it was asked to compare itself. Then yes/no questions; the code adds the points.
# Version 3 = blind choice of six + checklist (2: checklist with a self-compared guess, 1: free grade).
BESTIARY_JURY_VERSION = 3
CHECK_POINTS = {"animal": 4, "signature": 3, "colors": 1, "clean": 2}
GUESS_PROMPT = ("Das ist ein kleines Pixel-Sprite ({size}) eines Fantasie-Monsters, weich vergrößert. Beschreibe kurz, "
                "was du siehst (Körperform, Kopf, Augen, Anbauten, Farben). Wähle dann, auf welchem dieser Tiere es "
                "am ehesten beruht: {options}. Antworte nur mit JSON.")


def guess_schema(options: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": {"beschreibung": {"type": "string"},
                                             "tier": {"type": "string", "enum": options}},
            "required": ["beschreibung", "tier"]}


def animal_options(m: dict[str, Any], n: int = 6) -> list[str]:
    """The right animal and n-1 others, shuffled; fixed per monster so a verdict can be repeated."""
    rng = random.Random(f"{m['id']}:{m['animal']}")
    others = [a for a in ANIMALS if a.lower() != str(m["animal"]).lower()]
    opts = rng.sample(others, n - 1) + [m["animal"]]
    rng.shuffle(opts)
    return opts
CHECK_PROMPT = """Du prüfst ein kleines Pixel-Sprite ({size}) für ein Monster-Lexikon. Ein Sprite dieser Größe kann
keine Feinheiten zeigen (Fell, Glanz, kleine Blüten); prüfe nur die großen Merkmale.

Steckbrief: {name}, beruht auf: {animal}. Hauptfarbe: {main}, Akzent: {accent}.
Erkennungsmerkmal: {signature}
Beantworte mit true oder false:
- merkmal: Ist das Erkennungsmerkmal als großes Teil im Bild zu sehen (grob genügt)?
- farben: Ist die Hauptfarbe die vorherrschende Farbe des Körpers?
- sauber: Ist das Sprite sauber und lesbar (klarer Umriss, Gesicht erkennbar, keine Pixel-Fehler)?
Dazu ein kurzer Satz Begründung. Antworte nur mit JSON."""
CHECK_SCHEMA = {"type": "object", "properties": {k: {"type": "boolean"} for k in ("merkmal", "farben", "sauber")}
                | {"begruendung": {"type": "string"}}, "required": ["merkmal", "farben", "sauber", "begruendung"]}


def checklist_points(check: dict[str, Any]) -> int:
    return (CHECK_POINTS["animal"] * bool(check.get("tier")) + CHECK_POINTS["signature"] * bool(check.get("merkmal"))
            + CHECK_POINTS["colors"] * bool(check.get("farben")) + CHECK_POINTS["clean"] * bool(check.get("sauber")))


def judge_monster(client: Any, png: bytes, m: dict[str, Any], seed: int) -> dict[str, Any]:
    """Blind guess, then the checklist. Returns a verdict dict or {"status": "error"}."""
    from PIL import Image

    from atelier.client import ChatError
    from atelier.jury import _sprite_for_jury
    from atelier.tasks.builders import image_message

    img = _sprite_for_jury(png)
    with Image.open(io.BytesIO(png)) as im:  # older monsters are 32x32, newer 48x48
        size = f"{im.width}×{im.height}"

    def ask(text: str, schema: dict[str, Any]) -> dict[str, Any]:
        comp = client.chat([image_message(text, img)], max_tokens=600, temperature=0.0, seed=seed, reasoning="off",
                           response_format={"type": "json_schema", "json_schema": {"name": "jury", "schema": schema}})
        return json.loads(comp.content)

    try:
        opts = animal_options(m)
        g = ask(GUESS_PROMPT.format(size=size, options=", ".join(opts)), guess_schema(opts))
        guess = str(g.get("tier", ""))
        seen = str(g.get("beschreibung", ""))[:500]
        c = ask(CHECK_PROMPT.format(size=size, name=m["name"], animal=m["animal"], signature=m["signature"],
                                    main=COLORS.get(m["main_color"], m["main_color"]),
                                    accent=COLORS.get(m["accent_color"], m["accent_color"])), CHECK_SCHEMA)
    except (ChatError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return {"status": "error", "error": str(exc)[:300]}
    c["tier"] = guess.lower() == str(m["animal"]).lower()
    marks = [("Tier", c.get("tier")), ("Merkmal", c.get("merkmal")), ("Farben", c.get("farben")), ("sauber", c.get("sauber"))]
    reason = " · ".join(f"{k} {'✓' if v else '✗'}" for k, v in marks) + f". {str(c.get('begruendung', ''))[:300]}"
    return {"status": "ok", "points": checklist_points(c), "recognizable": bool(c.get("tier")),
            "seen": f"Blind gewählt aus {', '.join(opts)}: {guess}. {seen}", "reason": reason}


def jury_subject(m: dict[str, Any]) -> str:
    return (f"{m['name']}, ein selbst erfundenes Monster vom Typ {m['type']} (beruht auf: {m['animal']}). "
            f"Aussehen: {m['look']} Erkennungsmerkmal: {m['signature']}")


def judge(cfg: dict[str, Any], profile: dict[str, Any], ids: list[int] | None,
          emit: Callable[[dict[str, Any]], None]) -> int:
    """Let the local vision jury say whether each picture matches its profile (an estimate, kept apart
    from the grader points). Only drawn monsters without a verdict, or the given ids."""
    from rich.console import Console

    from atelier.jury import pick_jury

    con = connect()
    q = "SELECT * FROM monsters WHERE png IS NOT NULL"
    # without ids: pictures without a verdict, or with one from an older jury version (never mixed)
    rows = [dict(r) for r in con.execute(q + (" AND (jury_points IS NULL OR jury_version IS NOT ?)" if ids is None else ""),
                                         (BESTIARY_JURY_VERSION,) if ids is None else ())]
    if ids is not None:
        rows = [r for r in rows if r["id"] in ids]
    if not rows:
        return 0
    jury = pick_jury(cfg, profile, Console(quiet=True))
    if jury is None:
        emit({"event": "bestiarium", "phase": "jury_skipped", "message": "no local vision model (GGUF with mmproj)"})
        return 0
    n = 0
    for m, v in _verdicts(cfg, profile, jury, [(m, m["png"]) for m in rows], emit):
        con.execute("UPDATE monsters SET jury_model=?, jury_points=?, jury_recognizable=?, jury_seen=?, "
                    "jury_reason=?, jury_version=? WHERE id=?", (jury.name, v["points"], int(v["recognizable"]), v["seen"],
                                                v["reason"], BESTIARY_JURY_VERSION, m["id"]))
        con.commit()
        n += 1
        emit({"event": "bestiarium", "phase": "judged", "id": m["id"], "name": m["name"], "points": v["points"],
              "recognizable": v["recognizable"], "seen": v["seen"], "self_judged": jury.name == m["artist"]})
    return n


def _verdicts(cfg: dict[str, Any], profile: dict[str, Any], jury: Any, pictures: list[tuple[dict[str, Any], bytes]],
              emit: Callable[[dict[str, Any]], None]) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    """Load the jury once and judge each (monster, png); yields only successful verdicts."""
    emit({"event": "bestiarium", "phase": "load", "role": "jury", "model": jury.name})
    with serve(jury, cfg, profile, data_dir() / "logs", vision=True) as client:
        for i, (m, png) in enumerate(pictures):
            emit({"event": "bestiarium", "phase": "judge", "index": i, "count": len(pictures), "id": m["id"], "name": m["name"]})
            v = judge_monster(client, png, m, cfg["protocol"]["seed"])
            if v["status"] != "ok":
                emit({"event": "bestiarium", "phase": "judge_failed", "id": m["id"], "message": v.get("error", "")})
                continue
            yield m, v


def improve(cfg: dict[str, Any], profile: dict[str, Any], artist: Any, ids: list[int] | None,
            emit: Callable[[dict[str, Any]], None], below: int = RETRY_BELOW, seed: int | None = None) -> int:
    """One more try for pictures the jury scored below `below`: the artist redraws with the jury's verdict
    as feedback, then the jury judges the new picture. The better picture stays (ties keep the first);
    the first jury points and the number of retries are kept, so the second try stays visible.
    Artist and jury are loaded one after the other, never together."""
    from rich.console import Console

    from atelier.client import ChatError
    from atelier.jury import pick_jury

    con = connect()
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM monsters WHERE png IS NOT NULL AND jury_points IS NOT NULL AND jury_points < ? "
        "AND jury_version = ?", (below, BESTIARY_JURY_VERSION))]  # old verdicts: run `bestiarium jury` first
    if ids is not None:
        rows = [r for r in rows if r["id"] in ids]
    rows = [r for r in rows if not r.get("retries")] if ids is None else rows
    if not rows:
        return 0
    jury = pick_jury(cfg, profile, Console(quiet=True))
    if jury is None:
        emit({"event": "bestiarium", "phase": "jury_skipped", "message": "no local vision model (GGUF with mmproj)"})
        return 0
    rng = random.Random(seed)
    redrawn: list[tuple[dict[str, Any], dict[str, Any]]] = []
    emit({"event": "bestiarium", "phase": "load", "role": "artist", "model": artist.name})
    with serve(artist, cfg, profile, data_dir() / "logs") as client:
        for i, m in enumerate(rows):
            emit({"event": "bestiarium", "phase": "redraw", "index": i, "count": len(rows), "id": m["id"],
                  "name": m["name"], "model": artist.name, "points": m["jury_points"]})
            fb = {"points": m["jury_points"], "recognizable": m["jury_recognizable"], "seen": m["jury_seen"] or "",
                  "reason": m["jury_reason"] or ""}
            try:
                res = draw(client, m, cfg["protocol"]["system_prompt"], rng.randrange(1, 2**31), feedback=fb)
            except (TimeoutError, OSError, ValueError, ChatError) as exc:
                emit({"event": "bestiarium", "phase": "redraw_failed", "id": m["id"], "message": str(exc)[:200]})
                continue
            if res.get("png"):
                redrawn.append((m, res))
                emit({"event": "bestiarium", "phase": "drawn", "id": m["id"], "name": m["name"],
                      "score": res["score"], "seconds": res["seconds"], "retry": True})
    if not redrawn:
        return 0
    results = {m["id"]: res for m, res in redrawn}
    kept = 0
    for m, v in _verdicts(cfg, profile, jury, [(m, res["png"]) for m, res in redrawn], emit):
        first = m["first_jury_points"] if m.get("first_jury_points") is not None else m["jury_points"]
        con.execute("UPDATE monsters SET retries=COALESCE(retries, 0)+1, first_jury_points=? WHERE id=?", (first, m["id"]))
        better = v["points"] > m["jury_points"]
        if better:
            save_drawing(con, m["id"], artist.name, results[m["id"]])
            con.execute("UPDATE monsters SET jury_model=?, jury_points=?, jury_recognizable=?, jury_seen=?, "
                        "jury_reason=?, jury_version=? WHERE id=?", (jury.name, v["points"], int(v["recognizable"]), v["seen"],
                                                    v["reason"], BESTIARY_JURY_VERSION, m["id"]))
            kept += 1
        con.commit()
        emit({"event": "bestiarium", "phase": "rejudged", "id": m["id"], "name": m["name"], "before": m["jury_points"],
              "points": v["points"], "kept": "new" if better else "first", "seen": v["seen"]})
    return kept


def discover(cfg: dict[str, Any], profile: dict[str, Any], inventor: Any, artist: Any, count: int,
             emit: Callable[[dict[str, Any]], None], seed: int | None = None, with_jury: bool = True,
             retry: bool = True) -> list[int]:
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
    if with_jury and ids:  # last, after the artist is unloaded
        judge(cfg, profile, ids, emit)
        if retry:
            improve(cfg, profile, artist, ids, emit, seed=rng.randrange(1, 2**31))
    return ids


def as_json(m: dict[str, Any]) -> dict[str, Any]:
    """For the app: picture as data URI, no grid or timeline blobs."""
    import base64
    out = {k: v for k, v in m.items() if k not in ("png", "grid", "timeline")}
    out["type_en"] = TYPES_EN.get(m["type"], m["type"])
    out["img"] = "data:image/png;base64," + base64.b64encode(m["png"]).decode() if m.get("png") else None
    out["has_timeline"] = bool(m.get("timeline"))
    return out


# -- page ----------------------------------------------------------------------------------------

TYPE_HUE = {"Feuer": 18, "Wasser": 205, "Pflanze": 130, "Elektro": 50, "Eis": 190, "Erde": 30, "Stein": 35,
            "Luft": 175, "Gift": 285, "Geist": 260, "Metall": 220, "Licht": 45, "Schatten": 250, "Kristall": 315,
            "Traum": 330}

PAGE_CSS = """
.dex{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px;max-width:1080px;margin:0 auto;padding:0 24px 40px}
.mon{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px;box-shadow:var(--shadow)}
.mat{aspect-ratio:1;border-radius:8px;display:grid;place-items:center;background:radial-gradient(circle at 50% 60%,hsl(var(--hue) 70% 93%),var(--surface2) 70%)}
.mat img{width:86%;height:86%;object-fit:contain;image-rendering:pixelated}
.no{color:var(--muted);font-weight:700;font-size:12px}
.mon h3{margin:8px 0 4px;font-size:18px}
.type{display:inline-block;font-size:12px;font-weight:700;padding:1px 9px;border-radius:999px;background:hsl(var(--hue) 70% 92%);color:hsl(var(--hue) 60% 30%)}
.lore{font-style:italic;color:var(--ink2);font-size:14px;margin:8px 0}
.facts{font-size:13px;color:var(--ink2);margin:0}
.facts b{color:var(--ink)}
.pts{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.pill{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--surface2);border:1px solid var(--line)}
.seen{font-size:12.5px;color:var(--muted);margin-top:6px}
"""


def render_page(monsters: list[dict[str, Any]]) -> str:
    import base64
    import html as h

    from atelier.report.style import CSS

    en = os.environ.get("ATELIER_LANG", "").startswith("en")
    t = (lambda de, e: e) if en else (lambda de, e: de)
    cards = []
    for m in monsters:
        img = (f'<img src="data:image/png;base64,{base64.b64encode(m["png"]).decode()}" alt="{h.escape(m["name"])}">'
               if m.get("png") else f'<span class="no">{t("nicht gezeichnet", "not drawn")}</span>')
        typ = TYPES_EN.get(m["type"], m["type"]) if en else m["type"]
        pts = []
        if m.get("score") is not None:
            pts.append(f'<span class="pill" title="{t("Raster-Prüfer: Größe, Palette, Symmetrie, Umriss, Typfarben", "Canvas grader")}">'
                       f'{t("Prüfer", "Grader")} {m["score"]:.0f}</span>')
        if m.get("jury_points") is not None:
            own = t(" · eigenes Werk", " · own work") if m.get("jury_model") == m.get("artist") else ""
            pts.append(f'<span class="pill" title="{t("Schätzung eines lokalen Bildmodells", "Estimate of a local vision model")}">'
                       f'{t("Jury", "Jury")} {m["jury_points"]}/10{" ✓" if m.get("jury_recognizable") else ""}{own}</span>')
        if m.get("retries"):
            pts.append(f'<span class="pill" title="{t("Neu gezeichnet mit dem Jury-Urteil als Hinweis", "Redrawn with the jury verdict as a hint")}">'
                       f'{t("2. Versuch", "2nd try")} · {t("vorher", "before")} {m.get("first_jury_points")}/10</span>')
        seen = (f'<div class="seen">{t("Jury sieht", "Jury sees")}: {h.escape(m["jury_seen"] or "")}</div>'
                if m.get("jury_seen") else "")
        cards.append(f'''<article class="mon" style="--hue:{TYPE_HUE.get(m["type"], 220)}">
<div class="mat">{img}</div><div class="no">#{m["id"]:03d}</div><h3>{h.escape(m["name"])}</h3>
<span class="type">{h.escape(typ)}</span>
<p class="lore">{h.escape(m.get("lore") or "")}</p>
<p class="facts"><b>{t("Tier", "Animal")}:</b> {h.escape(m.get("animal") or "–")}<br>
<b>{t("Lebensraum", "Habitat")}:</b> {h.escape(m.get("habitat") or "–")}<br>
<b>{t("Merkmal", "Signature")}:</b> {h.escape(m.get("signature") or "–")}<br>
<b>{t("Erfunden von", "Invented by")}:</b> {h.escape(m.get("inventor") or "–")} · <b>{t("gezeichnet von", "drawn by")}:</b> {h.escape(m.get("artist") or "–")}</p>
<div class="pts">{"".join(pts)}</div>{seen}</article>''')
    title = t("Bestiarium", "Bestiary")
    empty = f'<p class="note">{t("Noch leer. bench bestiarium new --inventor MODELL", "Empty. bench bestiarium new --inventor MODEL")}</p>'
    return (f'<!DOCTYPE html><html lang="{"en" if en else "de"}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
            f'<style>{CSS}{PAGE_CSS}</style></head><body><header class="hero"><h1>{title}</h1>'
            f'<p>{len(monsters)} {t("Monster, erfunden und gezeichnet von lokalen Modellen", "monsters, invented and drawn by local models")}</p></header>'
            f'<div class="dex">{"".join(cards) or empty}</div></body></html>')
