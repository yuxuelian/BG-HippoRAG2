"""Instrumentation and frozen-control guard tests; no model or index calls."""
import importlib.util, json, sys, time
from pathlib import Path
import pytest

D = Path(__file__).resolve().parents[1] / 'experiment/experiment_script/dense-egr'
sys.path.insert(0, str(D))
spec = importlib.util.spec_from_file_location('dense_instrument', D / 'instrument.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


class FakeRag:
    def __init__(self):
        self.passage_reranker = type('R', (), {'rerank': lambda self, q, p, k, strict=False: list(range(k))})()
        self.embedding_model = type('E', (), {'encode': lambda self, t: [0.0], 'batch_encode': lambda self, t: [[0.0] for _ in t]})()
        self.qa_llm = type('Q', (), {'infer': lambda self, m: ('a', {}, False)})()

    def retrieve(self, qs, **kw):
        return ['doc']

    def dense_passage_retrieval(self, q):
        return [1, 2], [0.5, 0.4]


def test_meter_counts_without_changing_results():
    rag = FakeRag()
    meter = m.Meter().patch(rag)
    assert rag.retrieve(['q']) == ['doc']
    ids, scores = rag.dense_passage_retrieval('q')
    assert ids == [1, 2]
    assert rag.passage_reranker.rerank('q', ['a', 'b', 'c'], 2) == [0, 1]
    rag.embedding_model.encode('x')
    rag.embedding_model.batch_encode(['a', 'b'])
    rag.qa_llm.infer([])
    r = meter.report()
    assert r['retrieve_calls'] == 1 and r['dense_retrieval_calls'] == 1
    assert r['reranker_calls'] == 1 and r['embedding_calls'] == 2 and r['qa_calls'] == 1
    assert all(r[k] >= 0 for k in ('retrieve_seconds', 'dense_retrieval_seconds', 'rerank_seconds', 'embedding_seconds', 'qa_seconds'))


def test_meter_accumulates_across_calls():
    rag = FakeRag()
    meter = m.Meter().patch(rag)
    rag.retrieve(['a']); rag.retrieve(['b'])
    assert meter.report()['retrieve_calls'] == 2


def test_frozen_controls_reject_missing_startup(tmp_path, monkeypatch):
    spec2 = importlib.util.spec_from_file_location('dense_frozen', D / 'frozen_controls.py')
    f = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(f)
    monkeypatch.setattr(f, 'OUTPUT', tmp_path)
    snap = tmp_path / 'snap'; snap.mkdir()
    (snap / 'items.jsonl').write_text('')
    (snap / 'snapshot-manifest.json').write_text(json.dumps({'snapshot_sha256': 'x', 'baseline_root': str(tmp_path)}))
    args = ['frozen_controls.py', '--snapshot', str(snap), '--runtime', str(tmp_path / 'r.jsonl'),
            '--site-manifest', str(tmp_path / 's.json'), '--arm', 'egr-no-verifier', '--stage', 'smoke-100',
            '--output', str(tmp_path / 'out')]
    monkeypatch.setattr(sys, 'argv', args)
    with pytest.raises(ValueError):
        f.main()
