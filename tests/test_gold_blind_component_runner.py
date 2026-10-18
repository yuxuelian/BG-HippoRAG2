from pathlib import Path

SOURCE=Path('experiment/experiment_script/ablation/ABL02-dsrr-only/smoke100_repaired_components.py').read_text()


def test_runner_requires_runtime_projection_and_does_not_open_enriched_sources():
    assert "--runtime-projection" in SOURCE
    assert "runtime projection schema/Gold isolation violation" in SOURCE
    assert "decomposed-questions/items" not in SOURCE
    assert "SNAPSHOT=" not in SOURCE


def test_native_top_x_uses_exact_projected_native_prefix():
    assert "native_top30=info['native_top30']" in SOURCE
    assert "Native Top-x unavailable" in SOURCE
    assert "keys=native_top30[:requested_k]" in SOURCE
    assert "Native ranking prefix" in SOURCE
    assert "adapter.branches(info['question'],requested_k,0,round_number=0)" not in SOURCE
