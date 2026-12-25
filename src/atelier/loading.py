"""Watches a model while it loads, and starts it again when the load gets stuck.

Seen on Linux with a shared-memory GPU: now and then a load takes 80 instead of 15 seconds. Recorded on 2026-12-24:
the file cache of the model and its copy in graphics memory together fill the whole memory. The kernel then moves
parts of the model out of the graphics memory (13 GB fell to 4 GB, shared memory rose to 9 GB) although 13 GB of file
cache could go. A second start got through in 10 seconds. Why it gets through sometimes and sometimes not is open,
so every load leaves its numbers in loads.jsonl.

Only where the kernel reports the parts (detect.linux.memory_parts). Elsewhere a load runs as before.
"""

from __future__ import annotations

import json
import mmap
import threading
import time
from pathlib import Path
from typing import Any, Callable

STUCK_MB = 1500  # shared memory gained since the start of the load
STUCK_S = 5.0  # for this long, a load that gets through shows it for 1 or 2 seconds
NOT_BEFORE_S = 12.0
ROOM_S = 20.0
STEP = 512 << 20


def parts() -> dict[str, int] | None:
    from atelier.detect import system
    read = getattr(system, "memory_parts", None)
    return read() if read else None


class Watch:
    """with Watch(server): server.start(). Afterwards .stuck says whether it stopped the server."""

    def __init__(self, server: Any, may_stop: bool = True, every: float = 1.0):
        self.server, self.may_stop, self.every = server, may_stop, every
        self.stuck, self.seen = False, []
        self._since: float | None = None
        self._end = threading.Event()

    def look(self, t: float, now: dict[str, int]) -> bool:
        """One look at second t. True: stuck."""
        self.seen.append({"t": round(t), **now})
        if now["shared"] - self.seen[0]["shared"] < STUCK_MB:
            self._since = None
            return False
        self._since = t if self._since is None else self._since
        return t >= NOT_BEFORE_S and t - self._since >= STUCK_S

    def _run(self) -> None:
        t0 = time.monotonic()
        while (now := parts()) is not None:
            if self.look(time.monotonic() - t0, now) and self.may_stop:
                self.stuck = True
                return self.server.stop()
            if self._end.wait(self.every):
                return

    def __enter__(self) -> "Watch":
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._end.set()
        self._thread.join(timeout=35)

    def record(self, path: Path, model: str, seconds: float, ready: bool) -> None:
        if not self.seen:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"at": round(time.time()), "model": model, "seconds": round(seconds, 1), "ready": ready, "stuck": self.stuck, "seen": self.seen}) + "\n")
        except OSError:
            pass  # only for finding the cause


def make_room(stopped: Callable[[], bool] = lambda: False) -> None:
    """Ask for memory and give it back, so the driver and the file cache let go of theirs. No admin rights needed.

    It ends before other programs suffer: with little left, or as soon as much of their memory gets swapped out.
    """
    start, held, end = parts(), [], time.monotonic() + ROOM_S
    try:
        while start and time.monotonic() < end and not stopped():
            now = parts()
            if now["pool"] < 1000 or now["available"] < 2500 or now["swap_free"] < start["swap_free"] - 1000:
                break
            held.append(mmap.mmap(-1, STEP, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS | mmap.MAP_POPULATE))
    except OSError:
        pass  # no more to be had
    finally:
        for block in held:
            block.close()
