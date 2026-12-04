"""Keep long jobs running while the window is in the background.

Windows 11 puts processes without a foreground window into "efficiency mode" (EcoQoS) and lets
the PC sleep while a download or a measurement runs. Both stall the job until the user returns.
This module opts the current process out of power throttling and asks the system to stay awake
until the process ends. Display sleep stays allowed. Other systems: nothing to do.
"""

from __future__ import annotations

import sys

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
PROCESS_POWER_THROTTLING = 4  # PROCESS_INFORMATION_CLASS ProcessPowerThrottling
THROTTLE_EXECUTION_SPEED = 0x1
THROTTLE_IGNORE_TIMER_RESOLUTION = 0x4


def stay_awake() -> bool:
    """Best effort; returns True when the system accepted it."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class State(ctypes.Structure):
            _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

        # ControlMask set + StateMask clear = "never throttle this process" (also inherited by children).
        st = State(1, THROTTLE_EXECUTION_SPEED | THROTTLE_IGNORE_TIMER_RESOLUTION, 0)
        k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        ok = bool(k32.SetProcessInformation(k32.GetCurrentProcess(), PROCESS_POWER_THROTTLING,
                                            ctypes.byref(st), ctypes.sizeof(st)))
        k32.SetThreadExecutionState.restype = wintypes.DWORD
        ok = bool(k32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)) and ok
        return ok
    except Exception:  # noqa: BLE001 - old Windows versions lack SetProcessInformation; not fatal
        return False
