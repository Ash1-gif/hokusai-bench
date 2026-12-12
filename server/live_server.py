"""Hokusai Bench live server: friends' PCs send progress and results, the owner watches live.

Standard library only (http.server + sqlite3), one file, runs in a small container on Coolify.

Flow:
  1. Owner opens /admin (ADMIN_TOKEN), creates an invite link https://<host>/j/<code>.
  2. A friend pastes the link into the app (or `bench live join <link>`). The core calls
     POST /api/v1/join and gets its own device token.
  3. While the core works it sends events (state, profile, rows, score) to POST /api/v1/events
     and, at the end of a session, the report files to PUT /api/v1/files/<session>/<name>.
  4. /admin polls /api/admin/overview every 2 s.

Environment: ADMIN_TOKEN (required), DATA_DIR (default ./data), PORT (default 8000),
SERVER_NAME (shown in the app after joining).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DATA = Path(os.environ.get("DATA_DIR", "data"))
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
SERVER_NAME = os.environ.get("SERVER_NAME", "Hokusai Bench Live")
MAX_JSON = 4 * 1024 * 1024
MAX_FILE = 80 * 1024 * 1024
FILE_EXT = {".html": "text/html; charset=utf-8", ".json": "application/json", ".csv": "text/csv; charset=utf-8",
            ".jsonl": "application/x-ndjson", ".png": "image/png", ".gif": "image/gif", ".svg": "image/svg+xml"}
SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
HERE = Path(__file__).parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS invites (code TEXT PRIMARY KEY, label TEXT, created REAL, revoked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, token_hash TEXT UNIQUE, invite TEXT, name TEXT,
  app_version TEXT, created REAL, last_seen REAL, state TEXT, profile TEXT, score TEXT);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT, ts REAL, kind TEXT,
  session TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS events_dev ON events(device, id);
CREATE TABLE IF NOT EXISTS sessions (device TEXT, id TEXT, kind TEXT, started REAL, updated REAL, plan TEXT,
  finished INTEGER DEFAULT 0, PRIMARY KEY (device, id));
CREATE TABLE IF NOT EXISTS rows (device TEXT, session TEXT, key TEXT, ts REAL, data TEXT,
  PRIMARY KEY (device, session, key));
CREATE TABLE IF NOT EXISTS files (device TEXT, session TEXT, name TEXT, size INTEGER, uploaded REAL,
  PRIMARY KEY (device, session, name));
"""

_lock = threading.Lock()
_local = threading.local()


def db() -> sqlite3.Connection:
    c = getattr(_local, "db", None)
    if c is None:
        c = sqlite3.connect(DATA / "live.sqlite3", timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        _local.db = c
    return c


def init() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "files").mkdir(exist_ok=True)
    with _lock:
        db().executescript(SCHEMA)
        cols = {r[1] for r in db().execute("PRAGMA table_info(invites)")}
        if "max_devices" not in cols:  # 0 = group link (any number of PCs), 1 = personal link
            db().execute("ALTER TABLE invites ADD COLUMN max_devices INTEGER DEFAULT 0")
        db().commit()


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# -- rate limit (join and admin login) --------------------------------------------------------
_hits: dict[str, list[float]] = {}


def limited(key: str, per_min: int) -> bool:
    now = time.time()
    with _lock:
        if len(_hits) > 10000:  # forget old keys, the dict must not grow forever
            for k in [k for k, v in _hits.items() if not v or now - v[-1] >= 60]:
                del _hits[k]
        h = [t for t in _hits.get(key, []) if now - t < 60]
        h.append(now)
        _hits[key] = h
        return len(h) > per_min


# -- event handling ---------------------------------------------------------------------------
def store_events(device: str, events: list[dict]) -> int:
    now = time.time()
    n = 0
    with _lock:
        c = db()
        for ev in events[:2000]:
            if not isinstance(ev, dict):
                continue
            kind = str(ev.get("kind", ""))[:32]
            sess = str(ev.get("session") or "")[:64]
            data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
            ts = float(ev.get("ts") or now)
            blob = json.dumps(data, ensure_ascii=False)
            if kind == "row":
                key = str(data.get("attempt_key") or data.get("timestamp") or ts)[:200] + "|" + str(data.get("timestamp", ""))
                c.execute("INSERT OR REPLACE INTO rows VALUES (?,?,?,?,?)", (device, sess, key, ts, blob))
            elif kind == "profile":
                c.execute("UPDATE devices SET profile=? WHERE id=?", (blob, device))
            elif kind == "score":
                c.execute("UPDATE devices SET score=? WHERE id=?", (blob, device))
            if kind == "state":
                c.execute("UPDATE devices SET state=? WHERE id=?", (json.dumps({**data, "ts": ts}), device))
            if kind in ("session_start", "session_end") and sess:
                c.execute("INSERT INTO sessions (device,id,kind,started,updated,plan) VALUES (?,?,?,?,?,?) "
                          "ON CONFLICT(device,id) DO UPDATE SET updated=excluded.updated, "
                          "plan=COALESCE(excluded.plan, plan)",
                          (device, sess, str(data.get("type", "run")), ts, ts,
                           json.dumps(data.get("plan")) if data.get("plan") else None))
                if kind == "session_end":
                    c.execute("UPDATE sessions SET finished=? WHERE device=? AND id=?",
                              (1 if data.get("finished", True) else 0, device, sess))
            elif sess:
                c.execute("INSERT INTO sessions (device,id,kind,started,updated) VALUES (?,?,?,?,?) "
                          "ON CONFLICT(device,id) DO UPDATE SET updated=excluded.updated",
                          (device, sess, str(data.get("type", "run")), ts, ts))
            if kind != "row":  # rows live in their own table, the rest is the timeline
                c.execute("INSERT INTO events (device,ts,kind,session,data) VALUES (?,?,?,?,?)",
                          (device, ts, kind, sess, blob if len(blob) < 20000 else "{}"))
            n += 1
        c.execute("UPDATE devices SET last_seen=? WHERE id=?", (now, device))
        c.commit()
    return n


def overview() -> dict:
    c = db()
    devices = []
    for d in c.execute("SELECT * FROM devices ORDER BY last_seen DESC"):
        sessions = []
        for s in c.execute("SELECT * FROM sessions WHERE device=? ORDER BY started DESC LIMIT 20", (d["id"],)):
            rows = [json.loads(r["data"]) for r in c.execute(
                "SELECT data FROM rows WHERE device=? AND session=? ORDER BY ts", (d["id"], s["id"]))]
            files = [f["name"] for f in c.execute(
                "SELECT name FROM files WHERE device=? AND session=? ORDER BY name", (d["id"], s["id"]))]
            sessions.append({"id": s["id"], "type": s["kind"], "started": s["started"], "updated": s["updated"],
                             "finished": bool(s["finished"]), "plan": json.loads(s["plan"]) if s["plan"] else None,
                             "rows": [slim(r) for r in rows], "files": files})
        log = [{"ts": e["ts"], "kind": e["kind"], "session": e["session"], "data": json.loads(e["data"])}
               for e in c.execute("SELECT * FROM events WHERE device=? AND kind NOT IN ('state') "
                                  "ORDER BY id DESC LIMIT 40", (d["id"],))]
        devices.append({"id": d["id"], "name": d["name"], "invite": d["invite"], "app_version": d["app_version"],
                        "created": d["created"], "last_seen": d["last_seen"],
                        "state": json.loads(d["state"]) if d["state"] else None,
                        "profile": json.loads(d["profile"]) if d["profile"] else None,
                        "score": json.loads(d["score"]) if d["score"] else None,
                        "sessions": sessions, "log": log})
    invites = [{**dict(i), "used": c.execute("SELECT COUNT(*) FROM devices WHERE invite=?", (i["code"],)).fetchone()[0]}
               for i in c.execute("SELECT * FROM invites WHERE revoked=0 ORDER BY created DESC")]
    return {"now": time.time(), "devices": devices, "invites": invites}


SLIM_KEYS = ("model", "task_id", "task_title", "suite", "status", "score", "passed", "decode_tps", "prefill_tps",
             "ttft_s", "total_s", "case", "tps", "reasoning", "attempt", "quant", "grader_details", "timestamp",
             "error", "comparable", "on_ac_power")


def slim(r: dict) -> dict:
    return {k: r[k] for k in SLIM_KEYS if k in r}


# -- HTTP -------------------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "HokusaiLive/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # no IPs in the log
        pass

    # helpers
    def send(self, code: int, body: bytes | str | dict | list, ctype: str = "application/json",
             headers: dict | None = None) -> None:
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def err(self, code: int, msg: str) -> None:
        self.send(code, {"error": msg})

    def client_ip(self) -> str:
        # A proxy appends the address it saw, so only the last entry is trustworthy. Earlier entries
        # can come from the client and could be faked to dodge the rate limit.
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[-1].strip()

    def body(self, limit: int) -> bytes | None:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0:
            self.err(400, "bad length")
            return None
        if n > limit:
            self.err(413, "too large")
            return None
        return self.rfile.read(n) if n else b""

    def json_body(self) -> dict | None:
        raw = self.body(MAX_JSON)
        if raw is None:
            return None
        try:
            obj = json.loads(raw or b"{}")
        except ValueError:
            self.err(400, "bad json")
            return None
        if not isinstance(obj, dict):
            self.err(400, "bad json")
            return None
        return obj

    def device(self) -> str | None:
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            self.err(401, "missing token")
            return None
        row = db().execute("SELECT id FROM devices WHERE token_hash=?", (sha(auth[7:].strip()),)).fetchone()
        if not row:
            self.err(401, "unknown device; join again with a new link")
            return None
        return row["id"]

    def is_admin(self) -> bool:
        if not ADMIN_TOKEN:
            return False
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        val = cookie["hk_admin"].value if "hk_admin" in cookie else ""
        return hmac.compare_digest(val, sha("admin:" + ADMIN_TOKEN))

    # routes
    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        url = urlparse(self.path)
        p = url.path
        if p == "/health":
            return self.send(200, {"ok": True})
        if p == "/":
            return self.send(200, page("Hokusai Bench Live",
                                       "<p>This server collects live benchmark results from Hokusai Bench.</p>"
                                       "<p>Got an invite link? Open the app, go to <b>Leaderboard → Live link</b> "
                                       "and paste it there.</p>"), "text/html; charset=utf-8")
        m = re.fullmatch(r"/j/([A-Za-z0-9_-]{6,64})", p)
        if m:
            return self.send(200, page("Join Hokusai Bench Live",
                                       f"<p>This is an invite to <b>{esc(SERVER_NAME)}</b>.</p><ol>"
                                       "<li>Install and open Hokusai Bench.</li>"
                                       "<li>Go to <b>Leaderboard → Live link</b>.</li>"
                                       "<li>Paste this page's address and press <b>Connect</b>.</li></ol>"
                                       "<p>What is shared: hardware (CPU, GPU, RAM), model names, progress and "
                                       "results. Never: user name, host name, file paths or keys.</p>"
                                       f"<p><code>{esc('/j/' + m.group(1))}</code></p>"), "text/html; charset=utf-8")
        if p == "/admin":
            if not ADMIN_TOKEN:
                return self.send(503, page("Not configured", "<p>Set <code>ADMIN_TOKEN</code> on the server "
                                           "and redeploy.</p>"), "text/html; charset=utf-8")
            if not self.is_admin():
                return self.send(200, LOGIN_HTML, "text/html; charset=utf-8")
            return self.send(200, (HERE / "dashboard.html").read_bytes(), "text/html; charset=utf-8",
                             {"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                         "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'"})
        if p == "/api/admin/overview":
            if not self.is_admin():
                return self.err(401, "login")
            return self.send(200, overview())
        m = re.fullmatch(r"/admin/files/([A-Za-z0-9_-]+)/([^/]+)/([^/]+)", p)
        if m:
            if not self.is_admin():
                return self.err(401, "login")
            dev, sess, name = m.groups()
            if not (SAFE.match(sess) and SAFE.match(name)):
                return self.err(400, "bad name")
            f = DATA / "files" / dev / sess / name
            if not f.is_file():
                return self.err(404, "not found")
            ctype = FILE_EXT.get(f.suffix, "application/octet-stream")
            # Reports contain model output: sandbox them, away from the admin cookie.
            return self.send(200, f.read_bytes(), ctype,
                             {"Content-Security-Policy": "sandbox allow-scripts allow-popups"})
        self.err(404, "not found")

    def do_POST(self) -> None:
        p = urlparse(self.path).path
        if p == "/api/v1/join":
            if limited("join:" + self.client_ip(), 20):
                return self.err(429, "slow down")
            obj = self.json_body()
            if obj is None:
                return
            code = str(obj.get("code", ""))
            inv = db().execute("SELECT * FROM invites WHERE code=? AND revoked=0", (code,)).fetchone()
            if not inv:
                return self.err(404, "This invite link is not valid (any more).")
            used = db().execute("SELECT COUNT(*) FROM devices WHERE invite=?", (code,)).fetchone()[0]
            if inv["max_devices"] and used >= inv["max_devices"]:
                return self.err(409, "This personal invite link was already used. Ask for a new one.")
            dev, token = secrets.token_hex(6), secrets.token_urlsafe(32)
            name = re.sub(r"[^\w .,'()-]", "", str(obj.get("name") or ""))[:40]
            if not name:
                name = inv["label"] if inv["max_devices"] == 1 and inv["label"] else f"PC {used + 1}"
            with _lock:
                db().execute("INSERT INTO devices (id, token_hash, invite, name, app_version, created, last_seen) "
                             "VALUES (?,?,?,?,?,?,?)", (dev, sha(token), code, name,
                                                         str(obj.get("app_version", ""))[:20], time.time(), time.time()))
                db().commit()
            return self.send(200, {"device": dev, "token": token, "server": SERVER_NAME, "name": name})
        if p == "/api/v1/events":
            dev = self.device()
            if not dev:
                return
            obj = self.json_body()
            if obj is None:
                return
            evs = obj.get("events")
            if not isinstance(evs, list):
                return self.err(400, "events missing")
            return self.send(200, {"stored": store_events(dev, evs)})
        if p == "/admin/login":
            if limited("login:" + self.client_ip(), 10):
                return self.err(429, "slow down")
            raw = self.body(4096) or b""
            tok = parse_qs(raw.decode(errors="replace")).get("token", [""])[0]
            if not ADMIN_TOKEN or not hmac.compare_digest(tok, ADMIN_TOKEN):
                return self.send(403, page("Login", "<p>Wrong token. <a href='/admin'>Back</a></p>"),
                                 "text/html; charset=utf-8")
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            return self.send(303, b"", "text/plain", {
                "Location": "/admin",
                "Set-Cookie": f"hk_admin={sha('admin:' + ADMIN_TOKEN)}; HttpOnly; SameSite=Strict; Path=/; "
                              f"Max-Age=2592000{secure}"})
        if p == "/api/admin/invites":
            if not self.is_admin():
                return self.err(401, "login")
            obj = self.json_body()
            if obj is None:
                return
            if obj.get("revoke"):
                with _lock:
                    db().execute("UPDATE invites SET revoked=1 WHERE code=?", (str(obj["revoke"]),))
                    db().commit()
                return self.send(200, {"ok": True})
            code = secrets.token_urlsafe(12)
            max_devices = 0 if obj.get("group") else 1
            with _lock:
                db().execute("INSERT INTO invites (code, label, created, revoked, max_devices) VALUES (?,?,?,0,?)",
                             (code, str(obj.get("label", ""))[:40], time.time(), max_devices))
                db().commit()
            return self.send(200, {"code": code})
        if p == "/api/admin/devices":
            if not self.is_admin():
                return self.err(401, "login")
            obj = self.json_body()
            if obj is None:
                return
            if obj.get("delete"):
                dev = str(obj["delete"])
                with _lock:
                    for t in ("events", "rows", "files", "sessions"):
                        db().execute(f"DELETE FROM {t} WHERE device=?", (dev,))
                    db().execute("DELETE FROM devices WHERE id=?", (dev,))
                    db().commit()
                return self.send(200, {"ok": True})
            return self.err(400, "nothing to do")
        self.err(404, "not found")

    def do_PUT(self) -> None:
        m = re.fullmatch(r"/api/v1/files/([^/]+)/([^/]+)", urlparse(self.path).path)
        if not m:
            return self.err(404, "not found")
        dev = self.device()
        if not dev:
            return
        sess, name = m.groups()
        if not (SAFE.match(sess) and SAFE.match(name)) or Path(name).suffix not in FILE_EXT:
            return self.err(400, "bad name")
        raw = self.body(MAX_FILE)
        if raw is None:
            return
        folder = DATA / "files" / dev / sess
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / (name + ".tmp")
        tmp.write_bytes(raw)
        tmp.replace(folder / name)
        with _lock:
            db().execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?)", (dev, sess, name, len(raw), time.time()))
            db().commit()
        self.send(200, {"ok": True, "size": len(raw)})


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def page(title: str, body: str) -> str:
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width, initial-scale=1'><title>{esc(title)}</title><style>"
            "body{font:16px/1.5 system-ui,sans-serif;max-width:620px;margin:10vh auto;padding:0 20px;"
            "background:#f6f3ee;color:#2b2622}h1{font-size:1.5rem}code{background:#fff;padding:2px 6px;"
            "border-radius:4px}input,button{font:inherit;padding:8px 12px}</style></head><body>"
            f"<h1>{esc(title)}</h1>{body}</body></html>")


LOGIN_HTML = page("Hokusai Bench Live · Admin",
                  "<form method='post' action='/admin/login'><input type='password' name='token' "
                  "placeholder='Admin token' autofocus required> <button>Log in</button></form>")


def main() -> None:
    if not ADMIN_TOKEN:
        print("WARNING: ADMIN_TOKEN is not set: /admin stays locked. Set it in the environment and redeploy.",
              flush=True)
    try:
        init()
    except (OSError, sqlite3.Error) as exc:
        raise SystemExit(f"Cannot write to DATA_DIR={DATA.resolve()}: {exc}. Mount a writable volume there.")
    port = int(os.environ.get("PORT", "8000"))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    srv.daemon_threads = True
    print(f"Hokusai Bench Live on :{port}, data in {DATA.resolve()}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
