"""Offline mode: block every outgoing connection except to loopback, and log attempts.

The guard wraps socket.connect for this Python process. Child processes (llama-server,
sandboxed model code) are started without network access to other hosts: llama-server only
loads local files, and the code sandbox runs in its own network namespace on Linux.
"""

from __future__ import annotations

import ipaddress
import socket
import threading
import time
from typing import Any

_lock = threading.Lock()
_state: dict[str, Any] = {"active": False, "blocked": [], "allowed": 0, "since": None}
_orig_connect = socket.socket.connect
_orig_connect_ex = socket.socket.connect_ex
_orig_getaddrinfo = socket.getaddrinfo


class OfflineViolation(ConnectionRefusedError):
    pass


def _is_local(host: Any) -> bool:
    if host in ("localhost", "", None):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def _check(address: Any) -> None:
    if isinstance(address, tuple) and address:
        host = address[0]
    else:  # Unix sockets etc. stay local
        return
    with _lock:
        if _is_local(host):
            _state["allowed"] += 1
            return
        _state["blocked"].append({"time": time.strftime("%H:%M:%S"), "host": str(host)})
    raise OfflineViolation(f"Offline-Modus: Verbindung zu {host} blockiert")


def _connect(self, address):  # type: ignore[no-untyped-def]
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _check(address)
    return _orig_connect(self, address)


def _connect_ex(self, address):  # type: ignore[no-untyped-def]
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _check(address)
    return _orig_connect_ex(self, address)


def _getaddrinfo(host, *args, **kwargs):  # type: ignore[no-untyped-def]
    if not _is_local(host if not isinstance(host, bytes) else host.decode()):
        with _lock:
            _state["blocked"].append({"time": time.strftime("%H:%M:%S"), "host": str(host),
                                      "kind": "dns"})
        raise OfflineViolation(f"Offline-Modus: Namensauflösung für {host} blockiert")
    return _orig_getaddrinfo(host, *args, **kwargs)


def enable() -> None:
    socket.socket.connect = _connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _connect_ex  # type: ignore[method-assign]
    socket.getaddrinfo = _getaddrinfo  # type: ignore[assignment]
    _state.update(active=True, since=time.strftime("%Y-%m-%dT%H:%M:%S"))


def disable() -> None:
    socket.socket.connect = _orig_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _orig_connect_ex  # type: ignore[method-assign]
    socket.getaddrinfo = _orig_getaddrinfo  # type: ignore[assignment]
    _state["active"] = False


def report() -> dict[str, Any]:
    with _lock:
        return {
            "active": _state["active"],
            "since": _state["since"],
            "local_connections": _state["allowed"],
            "blocked_attempts": list(_state["blocked"]),
        }
