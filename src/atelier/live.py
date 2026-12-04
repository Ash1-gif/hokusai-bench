"""Live link: send progress and results to a Hokusai Bench Live server (opt-in).

Off until the user joins with an invite link (`bench live join <link>` or the app). Then every
long command sends what it does: state (download, measurement, jury), the hardware profile,
each finished attempt (a runs.jsonl row), the PC score and, at the end of a session, the report.

Privacy: everything passes `clean()` first. It removes file paths, the user name and the host
name; the server keeps no IP addresses. `--offline` turns the live link off. Uploading never
blocks or breaks a measurement: a background thread sends in batches and retries.
"""

from __future__ import annotations

import atexit
import getpass
import json
import os
import platform
import queue
import re
import socket
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from atelier import __version__
from atelier.config import data_dir

PATH_KEYS = {"path", "mmproj", "server", "bench", "folder", "dir", "file_path", "download_dir", "cwd", "exe"}
_ABS = re.compile(r"(?:[A-Za-z]:[\\/]|/|~[\\/])[^\s\"'<>|]*")
SECRET_KEYS = re.compile(r"(token|key|secret|password|authorization)", re.I)


class LiveError(Exception):
    pass


def config_path() -> Path:
    return data_dir() / "live.json"


def load() -> dict[str, Any] | None:
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def parse_link(link: str) -> tuple[str, str]:
    """https://host/j/<code> → (https://host, code)."""
    u = urlparse(link.strip())
    m = re.fullmatch(r"/j/([A-Za-z0-9_-]{6,64})/?", u.path or "")
    if u.scheme not in ("https", "http") or not u.netloc or not m:
        raise LiveError(_tr("Kein gültiger Einladungslink (erwartet: https://…/j/<code>)",
                            "Not a valid invite link (expected https://…/j/<code>)"))
    if u.scheme == "http" and u.hostname not in ("127.0.0.1", "localhost"):
        raise LiveError(_tr("Nur https-Links (außer localhost)", "Only https links (except localhost)"))
    return f"{u.scheme}://{u.netloc}", m.group(1)


def _tr(de: str, en: str) -> str:
    from atelier.hub import tr
    return tr(de, en)


def join(link: str, name: str = "") -> dict[str, Any]:
    import httpx

    from atelier import offline

    if offline.report()["active"]:
        raise LiveError(_tr("Offline-Modus: Live-Link gesperrt", "Offline mode: live link is blocked"))
    base, code = parse_link(link)
    try:
        r = httpx.post(f"{base}/api/v1/join", json={"code": code, "name": name.strip()[:40], "app_version": __version__},
                       timeout=20, headers={"User-Agent": "hokusai-bench"})
    except httpx.HTTPError as exc:
        raise LiveError(_tr("Server nicht erreichbar", "Server not reachable") + f": {exc}") from exc
    if r.status_code != 200:
        try:
            msg = r.json().get("error")
        except ValueError:
            msg = None
        raise LiveError(msg or f"HTTP {r.status_code}")
    res = r.json()
    cfg = {"server": base, "device": res["device"], "token": res["token"], "name": res.get("name", name),
           "server_name": res.get("server", ""), "joined": time.strftime("%Y-%m-%d %H:%M")}
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    _LINK.reset()
    return status()


def leave() -> None:
    config_path().unlink(missing_ok=True)
    _LINK.reset()


def status() -> dict[str, Any]:
    c = load()
    if not c:
        return {"active": False}
    return {"active": True, "server": c["server"], "server_name": c.get("server_name", ""), "name": c.get("name", ""),
            "joined": c.get("joined", "")}


# -- cleaning ---------------------------------------------------------------------------------
def _private_words() -> list[tuple[str, str]]:
    words = []
    home = str(Path.home())
    if len(home) > 3:
        words.append((home, "~"))
    for val, repl in ((_safe(getpass.getuser), "user"), (_safe(socket.gethostname), "host"),
                      (_safe(platform.node), "host")):
        if val and len(val) >= 3:
            words.append((val, repl))
    return words


def _safe(fn) -> str:
    try:
        return fn() or ""
    except Exception:  # noqa: BLE001
        return ""


_WORDS: list[tuple[str, str]] | None = None


def _scrub(s: str) -> str:
    global _WORDS
    if _WORDS is None:
        _WORDS = _private_words()
    for word, repl in _WORDS:
        if word in s:
            s = s.replace(word, repl)
        elif word.lower() in s.lower():
            s = re.sub(re.escape(word), repl, s, flags=re.I)
    # Absolute paths left in messages: keep only the file name.
    return _ABS.sub(lambda m: "…/" + re.split(r"[\\/]", m.group(0).rstrip("\\/"))[-1] if len(m.group(0)) > 2 else m.group(0), s)


def clean(obj: Any, key: str = "") -> Any:
    """Copy without paths, user name, host name or secrets."""
    if isinstance(obj, dict):
        return {k: clean(v, k) for k, v in obj.items() if not SECRET_KEYS.search(k) or k in ("prompt_tokens", "output_tokens")}
    if isinstance(obj, list):
        return [clean(v, key) for v in obj]
    if isinstance(obj, str):
        if key in PATH_KEYS and ("/" in obj or "\\" in obj):
            return re.split(r"[\\/]", obj.rstrip("\\/"))[-1]
        if key in ("base_url", "url") and obj.startswith("http"):
            return obj
        return _scrub(obj)
    return obj


def clean_profile(profile: dict[str, Any]) -> dict[str, Any]:
    p = {k: v for k, v in profile.items() if k not in ("agents", "env")}
    return clean(p)


# -- sending ----------------------------------------------------------------------------------
class _Link:
    def __init__(self) -> None:
        self.q: queue.Queue = queue.Queue(maxsize=20000)
        self.thread: threading.Thread | None = None
        self.cfg: dict | None = None
        self.loaded = False
        self.last_state = 0.0
        self.last_phase = ""
        self.lock = threading.Lock()
        self.failed = 0

    def reset(self) -> None:
        self.loaded = False
        self.cfg = None

    def active(self) -> bool:
        if not self.loaded:
            self.cfg = load()
            self.loaded = True
        if not self.cfg:
            return False
        from atelier import offline
        return not offline.report()["active"]

    def put(self, item: tuple) -> None:
        if not self.active():
            return
        try:
            self.q.put_nowait(item)
        except queue.Full:
            return
        with self.lock:
            if self.thread is None:
                self.thread = threading.Thread(target=self._worker, name="live-link", daemon=True)
                self.thread.start()
                atexit.register(self.flush)

    def _client(self):
        import httpx
        return httpx.Client(base_url=self.cfg["server"], timeout=httpx.Timeout(30, connect=10),
                            headers={"Authorization": f"Bearer {self.cfg['token']}", "User-Agent": "hokusai-bench"})

    def _worker(self) -> None:
        c = self._client()
        pending: list[dict] = []
        while True:
            try:
                item = self.q.get(timeout=1.0)
            except queue.Empty:
                item = None
            if item is not None:
                if item[0] == "event":
                    pending.append(item[1])
                    # gather what else is waiting, then send one batch
                    while len(pending) < 500:
                        try:
                            nxt = self.q.get_nowait()
                        except queue.Empty:
                            break
                        if nxt[0] != "event":
                            self._send_events(c, pending)
                            pending = []
                            self._send_file(c, *nxt[1:])
                            self.q.task_done()
                            continue
                        pending.append(nxt[1])
                        self.q.task_done()
                else:
                    self._send_events(c, pending)
                    pending = []
                    self._send_file(c, *item[1:])
                self.q.task_done()
            if pending:
                pending = self._send_events(c, pending)

    def _send_events(self, c, events: list[dict]) -> list[dict]:
        """Returns what is still to send (after a failure: everything, sent again on the next turn)."""
        if not events:
            return []
        for attempt in range(3):
            try:
                r = c.post("/api/v1/events", json={"events": events})
                if r.status_code == 401:  # device removed on the server: stop quietly
                    self.cfg = None
                    return []
                if r.status_code < 500:
                    self.failed = 0
                    return []
            except Exception:  # noqa: BLE001 - network trouble never stops the benchmark
                pass
            time.sleep(1 + 2 * attempt)
        self.failed += 1
        return events[-2000:] if self.failed < 30 else []

    def _send_file(self, c, session: str, path: Path) -> None:
        for attempt in range(3):
            try:
                body = path.read_bytes()
                if path.suffix in (".html", ".json", ".csv", ".jsonl"):
                    home = str(Path.home())
                    body = body.replace(home.encode(), b"~").replace(home.replace("\\", "\\\\").encode(), b"~")
                r = c.put(f"/api/v1/files/{session}/{path.name}", content=body,
                          headers={"Content-Type": "application/octet-stream"})
                if r.status_code < 500:
                    return
            except OSError:
                return
            except Exception:  # noqa: BLE001
                pass
            time.sleep(2 + 3 * attempt)

    def flush(self, timeout: float = 20) -> None:
        """Wait (bounded) until the queue is sent: called at the end of a command."""
        end = time.time() + timeout
        while time.time() < end and self.thread and self.thread.is_alive() and self.q.unfinished_tasks:
            time.sleep(0.1)
        time.sleep(0.2)


_LINK = _Link()


def active() -> bool:
    return _LINK.active()


def send(kind: str, session: str | None = None, **data: Any) -> None:
    if not _LINK.active():
        return
    _LINK.put(("event", {"kind": kind, "session": session, "ts": time.time(), "data": clean(data)}))


def state(phase: str, text: str = "", done: float | None = None, total: float | None = None,
          unit: str = "items", rate: float | None = None, session: str | None = None, force: bool = False) -> None:
    """Current activity; at most every 2 s unless the phase changes or it is finished."""
    if not _LINK.active():
        return
    now = time.time()
    finished = done is not None and total is not None and done >= total
    if not (force or finished or phase != _LINK.last_phase or now - _LINK.last_state >= 2):
        return
    _LINK.last_state, _LINK.last_phase = now, phase
    send("state", session, phase=phase, text=text, done=done, total=total, unit=unit, rate=rate)


def profile(p: dict[str, Any]) -> None:
    if _LINK.active():
        _LINK.put(("event", {"kind": "profile", "session": None, "ts": time.time(), "data": clean_profile(p)}))


def rows_from(path: Path, session: str) -> None:
    """All finished attempts of a session (again): the server keeps each once."""
    if not _LINK.active() or not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            send("row", session, **json.loads(line))
        except ValueError:
            continue


def upload(session: str, *files: Path) -> None:
    for f in files:
        if f.is_file() and f.stat().st_size < 80 * 1024 * 1024:
            _LINK.put(("file", session, f))


def flush(timeout: float = 20) -> None:
    if _LINK.thread:
        _LINK.flush(timeout)
