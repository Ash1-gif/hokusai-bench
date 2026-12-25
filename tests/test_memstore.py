"""Memory estimate from measured loads, and the plausibility limit for perplexity."""

from atelier import memstore, quant
from atelier.config import load_config
from atelier.runner import ram_need_mb

QWEN = {"name": "qwen", "path": "/nope/Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf", "file_size": 22_360_456_160}
# Buffers from a real load at 32768 tokens (experiments/blender, 2026-12-21).
REPORT = {"model_gpu_mb": 20798.8, "model_cpu_mb": 515.3, "kv_gpu_mb": 640.0, "compute_gpu_mb": 104.0,
          "compute_cpu_mb": 48.0}
TOTAL = 22106.1


def test_measured_memory_replaces_rule_of_thumb(monkeypatch, tmp_path):
    monkeypatch.setattr(memstore, "data_dir", lambda: tmp_path)
    cfg = load_config()
    reserve = cfg["tuning"]["ram_reserve_mb"]
    guess = ram_need_mb(QWEN, False, cfg, 32768)
    memstore.record(QWEN, 32768, REPORT)
    need = ram_need_mb(QWEN, False, cfg, 32768)
    assert abs(need - (TOTAL + memstore.PROCESS_MB + reserve)) < 1
    assert need < guess
    # KV cache grows with the context, a smaller one is not credited; other files stay on the guess.
    assert abs(ram_need_mb(QWEN, False, cfg, 65536) - need - 640) < 1
    assert ram_need_mb(QWEN, False, cfg, 8192) == need
    assert memstore.measured_mb({**QWEN, "file_size": 1}, 32768) is None


def test_no_measurement_from_incomplete_log_or_table_model(monkeypatch, tmp_path):
    monkeypatch.setattr(memstore, "data_dir", lambda: tmp_path)
    memstore.record(QWEN, 32768, None)
    memstore.record(QWEN, 32768, {"model_gpu_mb": 20798.8})
    memstore.record({**QWEN, "cpu_tensor_bytes": 5}, 32768, REPORT)
    assert memstore.measured_mb(QWEN, 32768) is None


def test_implausible_perplexity_is_marked():
    # Real final lines: gemma4-26b (2026-12-04), qwen3.6-35b (2026-12-12).
    bad = quant.parse("0.19.822.716 I Final estimate: PPL = 30699.3805 +/- 4501.26002")
    good = quant.parse("0.19.879.150 I Final estimate: PPL = 3.5590 +/- 0.14074")
    assert bad["ppl_reliable"] is False and bad["ppl"] == 30699.3805
    assert good["ppl_reliable"] is True


def test_report_shows_unreliable_perplexity_also_for_old_rows():
    from atelier.report import _quant_section
    row = {"task_id": "quant.kld", "model": "gemma4", "status": "ok", "ppl": 2139.0, "quant": "Q4_K_M"}
    html = _quant_section([row], [])
    assert "verlässlich" in html or "reliable" in html
