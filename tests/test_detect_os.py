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


def test_apps_group_and_protect():
    from atelier import apps
    procs = [{"pid": 1, "name": "chrome", "rss_mb": 900}, {"pid": 2, "name": "chrome", "rss_mb": 400},
             {"pid": 3, "name": "explorer.exe", "rss_mb": 300}, {"pid": 4, "name": "RustDesk.exe", "rss_mb": 200},
             {"pid": 5, "name": "tiny", "rss_mb": 20}, {"pid": 6, "name": "Spotify.exe", "rss_mb": 350},
             {"pid": 7, "name": "msedgewebview2.exe", "rss_mb": 500}]
    got = apps.group(procs, skip_pids={6})
    assert [a["name"] for a in got] == ["chrome"] and got[0]["rss_mb"] == 1300 and got[0]["pids"] == [1, 2]
    assert apps.is_protected("RustDesk.exe") and apps.is_protected("systemd-journald")
    assert apps.close_apps(["explorer"])[0]["ok"] is False  # protected: refused


def test_linux_gpu_pool_counts_unlisted_memory():
    from atelier.detect import linux

    # 32 GB total, 15 GB listed in buckets: 17 GB unlisted, 2 GB baseline -> 15 GB in the driver pool.
    meminfo = ("MemTotal: 32768000 kB\nMemFree: 4096000 kB\nActive: 6144000 kB\nInactive: 4096000 kB\n"
               "Unevictable: 0 kB\nSlab: 1024000 kB\nKernelStack: 0 kB\nPageTables: 0 kB\n")
    assert linux.gpu_pool_mb(meminfo) == (32768000 - 15360000) // 1024 - 2048
    # Everything listed: no pool, never negative.
    assert linux.gpu_pool_mb("MemTotal: 1000 kB\nMemFree: 1000 kB\n") == 0
    assert linux.gpu_pool_mb("") == 0
    # Newer kernel, real values while a 17 GB model was loaded: buffers in use are not free memory.
    assert linux.gpu_pool_mb(meminfo + "GPUActive: 21052072 kB\nGPUReclaim: 164980 kB\n") == 161
