"""Offline aggregation test with synthetic frozen/cost artifacts."""
import importlib.util, json, sys
from pathlib import Path
from types import SimpleNamespace
import pytest

D = Path(__file__).resolve().parents[1] / 'experiment/experiment_script/dense-egr'
sys.path.insert(0, str(D))
spec = importlib.util.spec_from_file_location('agg_fc', D / 'aggregate_frozen_cost.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def item(i, answer, ids=('chunk-a',)):
    return {'id': str(i), 'answer': answer, 'baseline_answer': 'gold', 'context_ids': list(ids),
            'initial_context_ids': list(ids), 'elapsed_seconds': 1.0,
            'cost': {'retrieve_calls': 1, 'retrieve_seconds': 0.5, 'dense_retrieval_calls': 0,
                     'dense_retrieval_seconds': 0.0, 'reranker_calls': 0, 'rerank_seconds': 0.0,
                     'embedding_calls': 0, 'embedding_seconds': 0.0, 'qa_seconds': 1.0, 'qa_calls': 1}}


def write_run(root, dataset, arm, items, manifest_name='manifest.json'):
    d = root / dataset / 'smoke-100' / 'items'; d.mkdir(parents=True, exist_ok=True)
    for x in items:
        (d / (x['id'] + '.json')).write_text(json.dumps(x))
    manifest = {'status': 'complete', 'completed': 100,
                'qa_usage': {'attempted': 100, 'prompt_tokens': 10, 'completion_tokens': 5},
                'retrieval_usage': {'attempted': 0}}
    (root / dataset / 'smoke-100' / manifest_name).write_text(json.dumps(manifest))


def test_frozen_and_cost_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(m, 'OUTPUT', tmp_path)
    gold_dir = tmp_path / 'gold'; gold_dir.mkdir()
    monkeypatch.setattr(m, 'GOLD', gold_dir)
    for dataset in m.DATASETS:
        (gold_dir / f'{dataset}.official_gold_evidence.jsonl').write_text(''.join(
            json.dumps({'id': str(i), 'question': 'q', 'answers': ['gold'],
                        'gold_evidence': {'evidence': [{'title': 't', 'text': 'x'}]}}) + '\n'
            for i in range(100)))
        base = [item(i, 'gold') for i in range(100)]
        write_run(tmp_path / 'same-evidence' / 'run-v1', dataset, 'egr', base, manifest_name='manifest.json')
        for arm in m.ARMS:
            write_run(tmp_path / 'same-evidence' / f'frozen-{arm}', dataset, arm, [item(i, 'gold') for i in range(100)],
                      manifest_name='manifest.json')
        for arm, _ in m.COST_ARMS:
            root = tmp_path / 'cost-v1' / dataset / arm
            write_run(root, '', arm, [item(i, 'gold') for i in range(100)], manifest_name='run-manifest.json')
    frozen = m.frozen_table(None)
    assert len(frozen) == 3 * (2 + len(m.ARMS))
    assert all(abs(r['em'] - 1.0) < 1e-9 for r in frozen)
    cost = m.cost_table('cost-v1')
    assert len(cost) == 3 * len(m.COST_ARMS)
    row = cost[0]
    assert row['retrieve_calls'] == 100 and row['qa_calls'] == 100
    assert row['p95_wall_s'] == 1.0 and row['final_k'] == 1.0
