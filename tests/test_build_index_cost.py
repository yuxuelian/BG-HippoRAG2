"""Instrumentation tests for the measured index builder; no model or index calls."""
import importlib.util
import json
import sys
from pathlib import Path
import pytest

D = Path(__file__).resolve().parents[1] / 'experiment/experiment_script/dense-egr'
sys.path.insert(0, str(D))
spec = importlib.util.spec_from_file_location('build_cost', D / '10_build_index_cost.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class FakeLLM:
    def __init__(self, metadata, cache=False):
        self.metadata = metadata
        self.cache = cache
        self.calls = 0
        self.global_config = 'cfg'

    def infer(self, *a, **kw):
        self.calls += 1
        return 'raw', self.metadata, self.cache


class FakeEmbedding:
    def __init__(self):
        self.batches = []

    def batch_encode(self, texts, **kw):
        self.batches.append(list(texts))
        return [[0.0] for _ in texts]

    def encode(self, text, **kw):
        self.batches.append([text])
        return [0.0]


def test_llm_proxy_counts_real_usage_and_forwards_attributes():
    led = m.CostLedger()
    inner = FakeLLM({'prompt_tokens': 7, 'completion_tokens': 3}, cache=True)
    proxy = m.CountingLLM(inner, led)
    assert proxy.global_config == 'cfg'
    proxy.infer([])
    assert led.llm_calls == 1 and led.llm_cache_hits == 1
    assert led.llm_prompt_tokens == 7 and led.llm_completion_tokens == 3


def test_llm_proxy_fails_on_missing_usage():
    led = m.CostLedger()
    with pytest.raises(RuntimeError, match='token usage'):
        m.CountingLLM(FakeLLM({}), led).infer([])
    # The request was issued, so it is counted, but no tokens are added and the build aborts.
    assert led.llm_calls == 1 and led.llm_prompt_tokens == 0 and led.llm_completion_tokens == 0


def test_llm_proxy_records_errors_without_usage():
    led = m.CostLedger()

    class Boom:
        def infer(self, *a, **kw):
            raise TimeoutError('endpoint down')

    with pytest.raises(TimeoutError):
        m.CountingLLM(Boom(), led).infer([])
    assert led.llm_errors == 1 and led.llm_calls == 0


def test_embedding_proxy_counts_requests_texts_chars():
    led = m.CostLedger()
    proxy = m.CountingEmbedding(FakeEmbedding(), led)
    proxy.batch_encode(['ab', 'cde'])
    proxy.encode('f')
    assert led.embedding_requests == 2
    assert led.embedded_texts == 3
    assert led.embedded_chars == 6


def test_report_separates_measured_and_unattributed_time(tmp_path):
    led = m.CostLedger()
    led.phase('corpus_load', 1.0)
    led.llm(2.0, {'prompt_tokens': 10, 'completion_tokens': 5}, False)
    led.embedding(1.0, 4, 40)
    led.openie_chunks_requested = 2
    report = led.report(dataset='hotpotqa', index_dir=tmp_path, chunks=4, corpus_sha='deadbeef')
    assert report['openie']['total_tokens'] == 15
    assert report['openie']['seconds_per_chunk'] == 1.0
    assert report['embedding']['texts_per_second'] == 4.0
    assert report['unattributed_seconds'] >= 0
    assert report['token_source'] == 'api_usage'


def test_read_corpus_rejects_gold_fields(tmp_path):
    good = tmp_path / 'c.jsonl'
    good.write_text('{"content": "Title\\ntext"}\n')
    contents, digest = m.read_corpus(good)
    assert contents == ['Title\ntext'] and len(digest) == 64
    bad = tmp_path / 'b.jsonl'
    bad.write_text(json.dumps({'content': 'x', 'gold_answers': ['y']}) + '\n')
    with pytest.raises(ValueError, match='content-only'):
        m.read_corpus(bad)


def test_projection_dedupes_by_content_identity(tmp_path):
    src = tmp_path / 'd.jsonl'
    rows = [{'id': '1', 'contexts': [{'title': 'A', 'text': 't'}, {'title': 'A', 'text': 't'}]},
            {'id': '2', 'contexts': [{'title': 'B', 'text': 'u'}]}]
    src.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
    contents, meta = m.project_corpus(src, 'hotpotqa')
    assert contents == ['A\nt', 'B\nu'] and meta == {'questions': 2, 'unique_documents': 2}


def test_refuses_shared_root_and_existing_target(tmp_path, monkeypatch):
    target = tmp_path / 'rebuild/hotpotqa'
    target.mkdir(parents=True)
    (target / 'leftover').write_text('x')
    argv = ['10_build_index_cost.py', '--dataset', 'hotpotqa', '--index-root', str(tmp_path / 'rebuild')]
    monkeypatch.setattr(sys, 'argv', argv)
    with pytest.raises(SystemExit, match='target already exists'):
        m.main()
