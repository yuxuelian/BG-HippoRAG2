from pathlib import Path

SOURCE=Path('experiment/experiment_script/ablation/ABL02-dsrr-only/smoke100_repaired_components.py').read_text()


def test_runner_requires_runtime_projection_and_does_not_open_enriched_sources():
    assert "--runtime-projection" in SOURCE
    assert "runtime projection schema/Gold isolation violation" in SOURCE
    assert "decomposed-questions/items" not in SOURCE
    assert "SNAPSHOT=" not in SOURCE


def test_native_top_x_is_retrieved_to_exact_per_query_count():
    assert "adapter.branches(info['question'],requested_k,0,round_number=0)" in SOURCE
    assert "Native Top-x unavailable" in SOURCE
    assert "len(native_extra)!=requested_k" in SOURCE
