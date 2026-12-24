"""Hardware and device state on macOS: sysctl, vm_stat, pmset (all part of the system).

Apple Silicon has unified memory: the GPU uses system RAM, there is no separate VRAM.
"""

from __future__ import annotations

import os
import re
import subprocess
from typing import Any


def _run(cmd: list[str], timeout: float = 5) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _sysctl(name: str) -> str | None:
    return _run(["sysctl", "-n", name]).strip() or None


def hardware() -> dict[str, Any]:
    total = mem_total_mb()
    model = _sysctl("hw.model")
    cpu = _sysctl("machdep.cpu.brand_string")
    return {
        "device_model": model,
        "vendor": "Apple" if model and model.startswith(("Mac", "iMac")) else None,
        "cpu": cpu,
        "cpu_threads": int(_sysctl("hw.logicalcpu") or 0) or os.cpu_count(),
        "ram_gb": round(total / 1024, 1) if total else None,
        "gpus_sysfs": [],
    }


def dedicated_gpus() -> list[dict[str, Any]]:
    return []  # Apple Silicon: unified memory. Old Intel Macs with eGPUs are not supported.


def mem_total_mb() -> int | None:
    value = _sysctl("hw.memsize")
    return int(value) // 2**20 if value and value.isdigit() else None


def parse_vm_stat(text: str) -> int | None:
    """Available memory in MB from `vm_stat`: free, inactive, speculative and purgeable pages."""
    m = re.search(r"page size of (\d+) bytes", text)
    if not m:
        return None
    page = int(m.group(1))
    pages = 0
    for key in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"):
        hit = re.search(rf"^{key}:\s+(\d+)", text, re.M)
        if hit:
            pages += int(hit.group(1))
    return pages * page // 2**20


def mem_available_mb() -> int | None:
    return parse_vm_stat(_run(["vm_stat"]))


def parse_pmset(text: str) -> dict[str, Any]:
    """`pmset -g batt`: power source and battery level."""
    on_ac = None
    if "AC Power" in text:
        on_ac = True
    elif "Battery Power" in text:
        on_ac = False
    battery = None
    m = re.search(r"(\d+)%;\s*([a-zA-Z ]+);", text)
    if m:
        battery = {"capacity_percent": m.group(1), "status": m.group(2).strip()}
    return {"on_ac_power": on_ac, "battery": battery}


def power() -> dict[str, Any]:
    info = parse_pmset(_run(["pmset", "-g", "batt"]))
    low_power = _run(["pmset", "-g"])
    m = re.search(r"lowpowermode\s+(\d)", low_power)
    profile = ("low-power" if m.group(1) == "1" else "default") if m else None
    return {**info, "power_profile": profile}


def core_times() -> list[tuple[int, int]]:
    return []   # unknown, not 0


def load_sample(seconds: float = 1.0) -> dict[str, Any]:
    # No cheap system-wide counter without extra tools: reported as unknown, not as 0.
    return {"cpu_busy_percent": None, "net_rx_mbit": None}


def energy_uj() -> int | None:
    return None


def battery_energy_wh() -> float | None:
    return None


def cpu_cores() -> dict[str, int | None]:
    """Logical CPUs, physical cores, performance cores (Apple Silicon: perflevel0)."""
    def num(name: str) -> int | None:
        v = _sysctl(name)
        return int(v) if v and v.isdigit() else None
    physical = num("hw.physicalcpu")
    perf = num("hw.perflevel0.physicalcpu")
    return {"logical": num("hw.logicalcpu") or os.cpu_count(), "physical": physical,
            "performance": perf if perf and physical and perf < physical else None}
