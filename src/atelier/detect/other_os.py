"""Minimal hardware info for Windows and macOS.

Full support follows in M3 (Windows: WMI/DXGI, powercfg) and M5 (macOS: sysctl, pmset).
Until then these functions return what the standard library can see.
"""

from __future__ import annotations

import os
import platform
from typing import Any


def hardware() -> dict[str, Any]:
    return {
        "device_model": None,
        "vendor": None,
        "cpu": platform.processor() or None,
        "cpu_threads": os.cpu_count(),
        "ram_gb": None,
        "gpus_sysfs": [],
    }


def mem_available_mb() -> int | None:
    return None


def mem_total_mb() -> int | None:
    return None


def power() -> dict[str, Any]:
    return {"on_ac_power": None, "battery": None, "power_profile": None}


def core_times() -> list[tuple[int, int]]:
    return []   # unknown, not 0


def load_sample(seconds: float = 1.0) -> dict[str, Any]:
    return {"cpu_busy_percent": None, "net_rx_mbit": None}


def energy_uj() -> int | None:
    return None


def battery_energy_wh() -> float | None:
    return None


def dedicated_gpus() -> list[dict[str, Any]]:
    return []


def cpu_cores() -> dict[str, int | None]:
    return {"logical": os.cpu_count(), "physical": None, "performance": None}
