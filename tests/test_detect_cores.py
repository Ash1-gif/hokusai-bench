from atelier.detect import linux


def _cpu(root, n, siblings):
    t = root / "system" / "cpu" / f"cpu{n}" / "topology"
    t.mkdir(parents=True)
    (t / "core_cpus_list").write_text(siblings)


def test_linux_cpu_cores_hybrid(tmp_path):
    for n in range(4):            # P-cores with SMT: cpu0+1, cpu2+3
        _cpu(tmp_path, n, f"{n - n % 2}-{n - n % 2 + 1}")
    for n in range(4, 8):         # E-cores, one thread each
        _cpu(tmp_path, n, str(n))
    (tmp_path / "cpu_core").mkdir()
    (tmp_path / "cpu_core" / "cpus").write_text("0-3")
    (tmp_path / "cpu_atom").mkdir()
    (tmp_path / "cpu_atom" / "cpus").write_text("4-7")
    assert linux.cpu_cores(tmp_path) == {"logical": 8, "physical": 6, "performance": 2}


def test_linux_cpu_cores_plain(tmp_path):
    for n in range(4):
        _cpu(tmp_path, n, str(n))
    assert linux.cpu_cores(tmp_path) == {"logical": 4, "physical": 4, "performance": None}
