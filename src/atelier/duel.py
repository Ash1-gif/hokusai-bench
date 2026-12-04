"""Duel: two artists, same task, replayed side by side.

Only one model fits on the GPU at a time (hard rule), so a duel is never drawn live in parallel.
Each MCP task records a timeline while it runs (every canvas or scene change, plus when the model
thinks and when it acts). The duel page replays two timelines on one shared clock, in real time or
faster. Who is faster on this PC finishes first; the clock is the measured one.

Blind by default: the page shows "Artist A" and "Artist B" until the viewer votes. The vote stays in
the browser and never counts towards the points.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import time
from pathlib import Path
from typing import Any

from atelier import scene3d
from atelier.report.style import CSS

MAX_EVENTS = 400  # per side in the page; scenes are pictures, so they are thinned out first


# -- recording (called by the runner) ------------------------------------------------------------

def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:  # a line cut off by a timeout
            continue
    return out


def collect_timeline(workdir: Path, wall0: float) -> dict[str, Any] | None:
    """Timeline of one attempt, times in seconds since the attempt started."""
    events = _read_jsonl(workdir / "timeline.jsonl")
    turns = _read_jsonl(workdir / "turns.jsonl")
    if not events and not turns:
        return None
    rel = lambda t: round(max(0.0, float(t) - wall0), 2)  # noqa: E731
    out_events = []
    for e in events:
        e = dict(e)
        e["t"] = rel(e["t"])
        out_events.append(e)
    return {"version": 1, "duration": rel(time.time()),
            "events": out_events,
            "turns": [{"t": rel(x["t"]), "phase": x.get("phase"), "turn": x.get("turn")} for x in turns]}


# -- choosing the two sides ----------------------------------------------------------------------

def _mode(reasoning: str | None) -> str:
    """'on' or 'off'. 'nicht abschaltbar' is the lowest effort of a model that cannot switch off."""
    return "on" if reasoning == "on" else "off"


def _attempt_no(row: dict[str, Any]) -> int:
    try:
        return int(str(row.get("attempt", "1")).split("/")[0])
    except ValueError:
        return 1


def candidates(runs: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """task id -> one entry per (run, model, thinking mode) that has a picture or a timeline."""
    out: dict[str, dict[tuple, dict[str, Any]]] = {}
    for i, run in enumerate(runs, 1):
        for r in run["rows"]:
            if not (r.get("timeline") or r.get("artifact")):  # speed and text tasks have nothing to show
                continue
            key = (i, r["model"], _mode(r.get("reasoning")))
            best = out.setdefault(r["task_id"], {}).get(key)
            # The first attempt, not the best one: a duel must not be cherry-picked.
            if best is None or (bool(r.get("timeline")), -_attempt_no(r)) > (bool(best["row"].get("timeline")),
                                                                              -_attempt_no(best["row"])):
                out[r["task_id"]][key] = {"run": i, "model": r["model"], "mode": key[2], "row": r,
                                          "dir": run["dir"], "device": r.get("device_label", "")}
    return {t: list(v.values()) for t, v in out.items() if len(v) >= 2}


def parse_pick(spec: str) -> tuple[int | None, str, str | None]:
    """'gptoss', 'gptoss@on', '2:qwen3@off' -> (run index or None, model, mode or None)."""
    run = None
    if ":" in spec:
        a, spec = spec.split(":", 1)
        run = int(a)
    mode = None
    if "@" in spec:
        spec, mode = spec.rsplit("@", 1)
        if mode not in ("on", "off"):
            raise ValueError(f"Denk-Modus '{mode}' unbekannt (on oder off)")
    return run, spec, mode


def pick(cands: list[dict[str, Any]], specs: list[str]) -> list[dict[str, Any]]:
    """The two sides. Without a mode, both sides get the same mode, preferring 'off' (standard runs)."""
    parsed = [parse_pick(s) for s in specs]
    if len(parsed) != 2:
        raise ValueError("Ein Duell braucht genau zwei Künstler, z. B. --models gptoss,qwen3")

    def matches(c: dict[str, Any], p: tuple[int | None, str, str | None], mode: str | None) -> bool:
        run, model, m = p
        return (run is None or c["run"] == run) and c["model"] == model and (m or mode) in (None, c["mode"])

    for mode in ("off", "on", None):
        sides = []
        for p in parsed:
            found = [c for c in cands if matches(c, p, mode) and c not in sides]
            if found:
                sides.append(found[0])
        if len(sides) == 2:
            return sides
    names = ", ".join(sorted({f"{c['model']}@{c['mode']}" for c in cands}))
    raise ValueError(f"Kein Paar gefunden. Vorhanden: {names}")


# -- page ----------------------------------------------------------------------------------------

def _scene_png(shapes: list[dict[str, Any]], size: int = 320) -> str:
    data = scene3d.render(scene3d.Scene.from_state(shapes), size=size)
    return "data:image/png;base64," + base64.b64encode(data).decode()


def _side_data(side: dict[str, Any]) -> dict[str, Any]:
    from atelier.report import _work

    r = side["row"]
    tl: dict[str, Any] = {}
    if r.get("timeline") and (side["dir"] / r["timeline"]).exists():
        tl = json.loads((side["dir"] / r["timeline"]).read_text(encoding="utf-8"))
    events = tl.get("events", [])
    # Drop repeated states, then thin out evenly; the last state always stays.
    slim, prev = [], None
    for e in events:
        sig = json.dumps(e.get("grid") or e.get("shapes"), sort_keys=True) + str(e.get("frame"))
        if sig != prev:
            slim.append(e)
            prev = sig
    if len(slim) > MAX_EVENTS:
        step = len(slim) / MAX_EVENTS
        slim = [slim[int(i * step)] for i in range(MAX_EVENTS - 1)] + [slim[-1]]
    out_events = []
    for e in slim:
        if e.get("kind") == "scene":
            out_events.append({"t": e["t"], "img": _scene_png(e.get("shapes") or [])})
        else:
            out_events.append({"t": e["t"], "w": e["w"], "h": e["h"], "grid": e["grid"],
                               "palette": e["palette"], "last": e.get("last"), "frame": e.get("frame", 0),
                               "frames": e.get("frames", 1)})
    jury = r.get("jury") or {}
    duration = r.get("total_s") or tl.get("duration") or 0
    return {"model": side["model"], "device": side["device"], "mode": side["mode"],
            "status": r.get("status"), "score": r.get("score"), "passed": r.get("passed"),
            "details": (r.get("grader_details") or "")[:300], "jury": jury.get("punkte"),
            "duration": round(float(duration), 1), "events": out_events, "turns": tl.get("turns", []),
            "calls": r.get("tool_calls_total"), "tokens": r.get("output_tokens"),
            "final": _work(side["dir"], r), "recorded": bool(events)}


TEXT = {
    "de": {"title": "Duell", "a": "Künstler A", "b": "Künstler B", "think": "denkt …", "act": "zeichnet",
           "done": "fertig", "timeout": "Zeitlimit", "error": "Fehler", "play": "Abspielen", "pause": "Pause",
           "end": "Zum Ende", "vote": "Wer hat es besser gemacht?", "tie": "Unentschieden",
           "better": "war besser", "yourvote": "Deine Wahl", "points": "Punkte", "jury": "Bild-Jury",
           "calls": "Werkzeug-Aufrufe", "tokens": "Ausgabe-Tokens", "norec": "keine Aufnahme (älterer Lauf)",
           "note": "Nacheinander gemessen, gemeinsam abgespielt: Auf einer GPU läuft immer nur ein Modell. "
                   "Die Uhr zeigt die gemessene Zeit. Deine Wahl bleibt in diesem Browser und zählt nicht "
                   "in die Punkte.",
           "thinking": {"on": "Denken an", "off": "Denken aus / niedrig"}, "reveal": "Namen zeigen",
           "seconds": "s"},
    "en": {"title": "Duel", "a": "Artist A", "b": "Artist B", "think": "thinking …", "act": "drawing",
           "done": "done", "timeout": "time limit", "error": "error", "play": "Play", "pause": "Pause",
           "end": "Skip to end", "vote": "Who did better?", "tie": "Tie",
           "better": "did better", "yourvote": "Your vote", "points": "Points", "jury": "Picture jury",
           "calls": "Tool calls", "tokens": "Output tokens", "norec": "no recording (older run)",
           "note": "Measured one after the other, replayed together: a GPU runs only one model at a time. "
                   "The clock shows the measured time. Your vote stays in this browser and does not count "
                   "towards the points.",
           "thinking": {"on": "Thinking on", "off": "Thinking off / low"}, "reveal": "Show names",
           "seconds": "s"},
}

DUEL_CSS = r"""
.duel{display:grid;grid-template-columns:1fr 1fr;gap:20px;max-width:1180px;margin:0 auto;padding:0 24px}
@media (max-width:760px){.duel{grid-template-columns:1fr}}
.side{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px;box-shadow:var(--shadow)}
.side h3{display:flex;justify-content:space-between;gap:8px;align-items:baseline}
.side .who{color:var(--muted);font-size:13px;min-height:1.4em}
.stage{margin:12px auto;width:100%;max-width:420px;aspect-ratio:1;border:10px solid var(--frame);border-radius:4px;
  background:repeating-conic-gradient(var(--mat1) 0 25%,var(--mat2) 0 50%) 0 0/24px 24px;display:grid;place-items:center}
.stage canvas,.stage img{width:100%;height:100%;image-rendering:pixelated;object-fit:contain}
.status{display:flex;justify-content:space-between;font-size:14px;color:var(--ink2);min-height:1.6em}
.status .phase.think{color:var(--accent)}
.status .phase.fin{color:var(--good);font-weight:600}
.status .phase.bad{color:var(--bad);font-weight:600}
.result{margin-top:8px;font-size:14px;color:var(--ink2)}
.result[hidden]{display:none}
.result b{color:var(--ink)}
.controls{max-width:1180px;margin:0 auto;padding:14px 24px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.controls input[type=range]{flex:1;min-width:200px}
.controls .clock{font-variant-numeric:tabular-nums;min-width:90px;text-align:right}
button{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid var(--line);background:var(--surface2);color:var(--ink);cursor:pointer}
button.on,button.primary{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
.vote{max-width:1180px;margin:0 auto;padding:10px 24px 30px;text-align:center}
.vote .btns{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:8px}
.note{color:var(--muted);font-size:13px;max-width:760px;margin:8px auto 0}
"""

JS = r"""
const D=JSON.parse(document.getElementById('duel-data').textContent), T=D.text;
const maxT=Math.max(...D.sides.map(s=>s.duration),0.1);
let now=0, speed=4, playing=true, last=performance.now(), revealed=!D.blind;
const $=s=>document.querySelector(s);
const range=$('#scrub'); range.max=maxT; range.step=0.1;
function evAt(list,t){let lo=-1;for(let i=0;i<list.length;i++){if(list[i].t<=t)lo=i;else break;}return lo<0?null:list[lo];}
function drawGrid(cv,e){const w=e.w,h=e.h,px=Math.max(1,Math.floor(420/Math.max(w,h)));
  if(cv.width!==w*px||cv.height!==h*px){cv.width=w*px;cv.height=h*px;}
  const ctx=cv.getContext('2d');ctx.clearRect(0,0,cv.width,cv.height);
  e.grid.forEach((row,y)=>[...row].forEach((ch,x)=>{const c=e.palette[ch];
    if(c){ctx.fillStyle=c;ctx.fillRect(x*px,y*px,px,px);}else if(!(ch in e.palette)){ctx.fillStyle='#ff00ff';ctx.fillRect(x*px,y*px,px,px);}}));}
function render(){
  D.sides.forEach((s,i)=>{const el=document.getElementById('side'+i), cv=el.querySelector('canvas'), img=el.querySelector('img');
    const fin=now>=s.duration; const e=evAt(s.events,now);
    if(fin&&s.final){img.src=s.final;img.hidden=false;cv.hidden=true;}
    else if(e&&e.img){if(img.dataset.t!==String(e.t)){img.src=e.img;img.dataset.t=e.t;}img.hidden=false;cv.hidden=true;}
    else if(e){drawGrid(cv,e);cv.hidden=false;img.hidden=true;}
    else{cv.hidden=false;img.hidden=true;const ctx=cv.getContext('2d');ctx.clearRect(0,0,cv.width,cv.height);}
    const ph=el.querySelector('.phase'), tu=evAt(s.turns,now);
    if(fin){const ok=s.status==='ok';ph.className='phase '+(ok?'fin':'bad');
      ph.textContent=(ok?T.done:(s.status==='timeout'?T.timeout:T.error))+' · '+s.duration.toFixed(1)+' '+T.seconds;}
    else if(!s.recorded){ph.className='phase';ph.textContent=T.norec;}
    else if(!e&&(!tu||tu.phase==='think')){ph.className='phase think';ph.textContent=T.think;}
    else if(tu&&tu.phase==='think'){ph.className='phase think';ph.textContent=T.think+' ('+tu.turn+')';}
    else{ph.className='phase';ph.textContent=T.act+(e&&e.last?': '+e.last:'');}
    el.querySelector('.res').hidden=!(fin&&revealed);
    el.querySelector('.who').textContent=revealed?s.model+' · '+T.thinking[s.mode]+' · '+s.device:' ';});
  $('#clock').textContent=Math.min(now,maxT).toFixed(1)+' / '+maxT.toFixed(1)+' '+T.seconds;
  range.value=now; $('#play').textContent=playing?T.pause:T.play;}
function tick(t){const dt=(t-last)/1000;last=t;if(playing){now+=dt*speed;if(now>=maxT){now=maxT;playing=false;}}render();requestAnimationFrame(tick);}
$('#play').onclick=()=>{if(now>=maxT)now=0;playing=!playing;};
$('#end').onclick=()=>{now=maxT;playing=false;};
range.oninput=()=>{now=+range.value;playing=false;};
document.querySelectorAll('[data-speed]').forEach(b=>b.onclick=()=>{speed=+b.dataset.speed;
  document.querySelectorAll('[data-speed]').forEach(x=>x.classList.toggle('on',x===b));});
const key='duel:'+D.key;
function showVote(){const v=localStorage.getItem(key);if(v!==null){revealed=true;
  $('#voted').textContent=T.yourvote+': '+(v==='tie'?T.tie:D.sides[+v].model+' '+T.better);}}
document.querySelectorAll('[data-vote]').forEach(b=>b.onclick=()=>{localStorage.setItem(key,b.dataset.vote);now=maxT;playing=false;showVote();});
$('#reveal')&&($('#reveal').onclick=()=>{revealed=true;});
showVote();requestAnimationFrame(tick);
"""


def render_page(task: dict[str, Any], sides: list[dict[str, Any]], blind: bool = True, lang: str = "de") -> str:
    tx = TEXT.get(lang, TEXT["de"])
    data = [_side_data(s) for s in sides]
    key = hashlib.sha256(json.dumps([task["id"]] + [[d["model"], d["mode"], d["device"]] for d in data])
                         .encode()).hexdigest()[:12]
    payload = {"sides": data, "blind": blind, "text": tx, "key": key}
    esc = html.escape

    def side_html(i: int, d: dict[str, Any]) -> str:
        name = tx["a"] if i == 0 else tx["b"]
        score = "–" if d["score"] is None else f"{d['score']:.0f}"
        jury = "" if d["jury"] is None else f" · {tx['jury']}: <b>{d['jury']}</b>"
        extra = []
        if d["calls"] is not None:
            extra.append(f"{tx['calls']}: {d['calls']}")
        if d["tokens"]:
            extra.append(f"{tx['tokens']}: {d['tokens']}")
        return (f'<div class="side" id="side{i}"><h3><span>{esc(name)}</span></h3><div class="who"></div>'
                f'<div class="stage"><canvas width="420" height="420"></canvas><img alt="" hidden></div>'
                f'<div class="status"><span class="phase"></span></div>'
                f'<div class="result res" hidden>{tx["points"]}: <b>{score}</b>{jury}<br>'
                f'{esc(" · ".join(extra))}<br><span style="color:var(--muted)">{esc(d["details"])}</span></div></div>')

    speeds = "".join(f'<button data-speed="{s}"{" class=on" if s == 4 else ""}>{s}×</button>' for s in (1, 4, 16, 64))
    reveal = f'<button id="reveal">{tx["reveal"]}</button>' if blind else ""
    # </script> inside the JSON would end the script tag early.
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(tx['title'])} · {esc(task['title'])}</title><style>{CSS}{DUEL_CSS}</style></head><body>
<header class="hero"><h1>{esc(tx['title'])}</h1><p>{esc(task['title'])}</p><p class="note">{esc(tx['note'])}</p></header>
<div class="controls"><button id="play" class="primary">{tx['pause']}</button>{speeds}
<input type="range" id="scrub" min="0" value="0" aria-label="Zeit"><span class="clock" id="clock"></span>
<button id="end">{tx['end']}</button>{reveal}</div>
<div class="duel">{side_html(0, data[0])}{side_html(1, data[1])}</div>
<div class="vote"><b>{tx['vote']}</b><div class="btns">
<button data-vote="0">{tx['a']} {tx['better']}</button><button data-vote="tie">{tx['tie']}</button>
<button data-vote="1">{tx['b']} {tx['better']}</button></div><p id="voted"></p></div>
<script type="application/json" id="duel-data">{blob}</script><script>{JS}</script></body></html>"""


def lang_default() -> str:
    return "en" if os.environ.get("ATELIER_LANG", "").lower().startswith("en") else "de"
