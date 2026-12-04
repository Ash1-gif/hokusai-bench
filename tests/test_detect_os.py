"""OS modules: parsers run on every system, Windows/macOS calls must fail soft elsewhere."""

from atelier.detect import macos, windows

VM_STAT = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               10000.
Pages active:                            200000.
Pages inactive:                           50000.
Pages speculative:                         5000.
Pages purgeable:                           1000.
"""


def test_vm_stat_available():
    assert macos.parse_vm_stat(VM_STAT) == (10000 + 50000 + 5000 + 1000) * 16384 // 2**20
    assert macos.parse_vm_stat("") is None


def test_pmset():
    ac = macos.parse_pmset("Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t87%; charging; 0:40 remaining")
    assert ac["on_ac_power"] is True and ac["battery"] == {"capacity_percent": "87", "status": "charging"}
    bat = macos.parse_pmset("Now drawing from 'Battery Power'\n -InternalBattery-0\t55%; discharging; 3:10")
    assert bat["on_ac_power"] is False
    assert macos.parse_pmset("")["on_ac_power"] is None


def test_windows_module_fails_soft_elsewhere(monkeypatch):
    import sys
    if sys.platform == "win32":
        assert windows.mem_total_mb()
        return
    assert windows.mem_total_mb() is None and windows.mem_available_mb() is None
    assert windows.power()["on_ac_power"] is None
    assert windows.gpus() == [] and windows.dedicated_gpus() == []
    assert windows._vendor("NVIDIA GeForce RTX 4070") == "NVIDIA"
    assert windows._vendor("Intel(R) Arc(TM) Graphics") == "Intel"
