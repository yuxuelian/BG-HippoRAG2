"""Tests for isolated budget controls; no service/model/index loads."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT/'experiment/sef-budget-controls'
spec = importlib.util.spec_from_file_location('budget_run', ROOT/'experiment/experiment_script/dcfrag/budget_control_runtime.py')
budget = importlib.util.module_from_spec(spec)
spec.loader.exec_module(budget)


def source():
    return {'query_id': 'q1', 'question': 'question?', 'merged_passage_keys': [f'p{i}' for i in range(20)],
            'candidate_passage_keys': [f'p{i}' for i in range(20)], 'status': 'completed',
            'config': {'sef_enabled': False, 'dcd_enabled': False}}


def reference(s):
    return {**s, 'config': {'sef_enabled': True, 'dcd_enabled': False},
            'sef_scores': [{'passage_key': k, 'label': int(i in (2, 7, 15)), 'probability': .8 if i in (2, 7, 15) else .1}
                           for i, k in enumerate(s['merged_passage_keys'])],
            'final_context_passage_keys': ['p2', 'p7', 'p15']}


def test_fixed_and_matching_semantics():
    s = source(); r = reference(s)
    assert budget.choose(s, None, 'top5') == s['merged_passage_keys'][:5]
    assert budget.choose(s, None, 'top10') == s['merged_passage_keys'][:10]
    assert budget.choose(s, r, 'matched') == ['p0', 'p1', 'p2']
    assert budget.choose(s, r, 'sef') == ['p2', 'p7', 'p15']
    assert budget.choose(s, None, 'all') == s['merged_passage_keys']


def test_fallback_count_matches_runtime():
    s = source(); r = reference(s)
    for x in r['sef_scores']: x['label'] = 0; x['probability'] = .1
    r['sef_scores'][7]['probability'] = .19
    r['final_context_passage_keys'] = ['p7']; r['sef_empty_context_fallback'] = True
    assert budget.choose(s, r, 'matched') == ['p0']
    assert budget.choose(s, r, 'sef') == ['p7']


def test_mismatch_rejected():
    s = source(); r = reference(s); r['merged_passage_keys'] = list(reversed(s['merged_passage_keys']))
    with pytest.raises(ValueError, match='snapshot mismatch'): budget.choose(s, r, 'matched')
    r = reference(s); r['final_context_passage_keys'] = ['p0']
    with pytest.raises(ValueError, match='inconsistent'): budget.choose(s, r, 'matched')
    with pytest.raises(ValueError, match='required'): budget.choose(s, None, 'matched')
    with pytest.raises(ValueError, match='Insufficient'): budget.choose({**s, 'merged_passage_keys': ['p0']}, None, 'top5')


def test_ownership_and_source_overlap():
    with pytest.raises(ValueError, match='inside'): budget.owned_output(ROOT/'experiment/experiment_results/new', [])
    with pytest.raises(ValueError, match='overlaps'): budget.owned_output(DIRECTORY/'results/source/new', [DIRECTORY/'results/source'])


def test_prepare_prefix_and_native_rank(tmp_path):
    s = source(); r = reference(s)
    runtime = tmp_path/'runtime.jsonl'; runtime.write_text(json.dumps({'id': 'q1', 'question': 'question?'})+'\n')
    for name, row in [('source', s), ('sef', r)]:
        d = tmp_path/name; (d/'results').mkdir(parents=True)
        (d/'results/q1.json').write_text(json.dumps(row))
        (d/'run-contract.json').write_text(json.dumps({'dataset': 'hotpotqa', 'limit': 1, 'runtime_input': str(runtime), 'index_fingerprint': 'sealed'}))
    rows, _ = budget.prepare(tmp_path/'source', tmp_path/'sef', 'hotpotqa', 'native', 'matched', 1)
    assert rows[0]['selected'] == ['p0', 'p1', 'p2']
    runtime.write_text(json.dumps({'id': 'q1', 'question': 'question?', 'answer': 'not allowed'})+'\n')
    with pytest.raises(ValueError, match='Gold-blind'): budget.prepare(tmp_path/'source', None, 'hotpotqa', 'native', 'top5', 1)
