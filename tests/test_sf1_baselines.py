import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'experiment/experiment_script/dense-egr'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'experiment/experiment_script/evaluation'))

import pytest


def _module():
    import sf1_baselines
    return sf1_baselines


def test_aggregate_counts_em_hits_as_full_credit():
    m = _module()
    rows = [
        {'id': 'a', 'em': 1.0, 'semantic_score': 1.0, 'category': 'exact_match'},
        {'id': 'b', 'em': 0.0, 'semantic_score': 0.5, 'category': 'partial'},
        {'id': 'c', 'em': 0.0, 'semantic_score': 0.0, 'category': 'wrong'},
        {'id': 'd', 'em': 0.0, 'semantic_score': 1.0, 'category': 'equivalent'},
    ]
    s = m.aggregate(rows, 'CatRAG', 'hotpotqa')
    assert s['n'] == 4
    assert s['em'] == pytest.approx(0.25)
    assert s['sf1'] == pytest.approx(0.625)
    assert s['em0_n'] == 3
    assert s['em0_semantic_mean'] == pytest.approx(0.5)
    assert s['partial_credit_gain_pct'] == pytest.approx(37.5)
    assert s['official_aggregate_valid'] is True
    assert s['judge_calls'] == 0


def test_aggregate_flags_gold_conflict():
    m = _module()
    rows = [
        {'id': 'a', 'em': 0.0, 'semantic_score': 0.0, 'category': 'gold_conflict'},
        {'id': 'b', 'em': 1.0, 'semantic_score': 1.0, 'category': 'exact_match'},
    ]
    s = m.aggregate(rows, 'PropRAG', 'musique')
    assert s['gold_conflicts'] == ['a']
    assert s['official_aggregate_valid'] is False


def test_reported_em_matches_source_metadata():
    m = _module()
    expected = {'HippoRAG': (0.563, 0.552, 0.270), 'CatRAG': (0.581, 0.528, 0.294),
                'PropRAG': (0.590, 0.525, 0.287)}
    for baseline, ems in expected.items():
        got = tuple(m.SOURCES[baseline]['reported_em'][d] for d in m.DATASETS)
        assert got == pytest.approx(ems)


def test_request_body_is_built_from_item_data():
    """Regression: build_request must embed the job's own data, not a loop leftover."""
    m = _module()
    import inspect
    src = inspect.getsource(m.arm)
    assert 'def build_request(mode, item_data):' in src
    assert "messages': judge_messages(item_data)" in src
    assert 'build_request(mode, data)' in src


def test_judge_config_uses_each_baseline_file(tmp_path):
    m = _module()
    seen = {}
    for baseline in m.BASELINES:
        cfg, key, identity = m.judge_config(baseline)
        seen[baseline] = identity
        assert identity['chat_model'] == cfg['chat_model']
        assert identity['config_path'].endswith(f'baseline/{baseline}/experiment/shared/common_config/common_config.yaml')
        assert key
    assert len({v['config_sha256'] for v in seen.values()}) >= 2
