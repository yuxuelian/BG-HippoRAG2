#!/usr/bin/env python3
"""Aligned-context, fully metered runner for the HippoRAG2 family.

Arms
  dense-egr       BG-HippoRAG2 (DCS + EGR). Its final unique context count K_q
                  defines the per-question context budget for every other method.
  native-matched  HippoRAG2 with exactly K_q passages (native retrieval prefix,
                  native QA prompt) where K_q is read from the dense-egr run.
  native5/dense/egr  ablation arms (optional; same metering, native contexts).

Differences from the sealed runtime.py, all in service of honest cost accounting:
  * no Native Top-20 cache and no LLM response cache: every retrieval, fact-filter,
    dense-recall, rerank and QA request is a real, metered request;
  * the DCS candidate set is computed once per question (memoised) instead of once
    for bookkeeping and again inside QA;
  * decomposition plans are read from the frozen file only (never a live remote
    call); their recorded usage is added as a separate external cost bucket the
    first time EGR requests a plan for a question;
  * Gold is never read here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # BG-HippoRAG2-code
EXP = ROOT / 'experiment'
SHARED = EXP / 'shared'
SEALED = EXP / 'sealed/full1000-three-datasets-v1'
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(EXP / 'experiment_script/dense-egr'))
os.environ.setdefault('DEGR_SHARED', str(SHARED))

import cost_meter  # noqa: E402

ARMS = {
    'native5': {'dense_enabled': False, 'egr_enabled': False},
    'dense': {'dense_enabled': True, 'egr_enabled': False},
    'egr': {'dense_enabled': False, 'egr_enabled': True},
    'dense-egr': {'dense_enabled': True, 'egr_enabled': True},
    'native-matched': {'dense_enabled': False, 'egr_enabled': False},
}
OLD_PREFIX = '/home/kaibo/DCF-RAG/jcr-dense-only/experiment2'
OLD_RUN = SEALED


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def key(qid):
    return hashlib.sha256(str(qid).encode()).hexdigest()


def atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n')
    os.replace(tmp, path)


def read_rows(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()]


class FrozenPlans(dict):
    """Frozen decomposition lookup. Never calls a remote model; meters recorded usage once per question."""

    def __init__(self, rows, meter):
        super().__init__()
        self.rows, self.meter = rows, meter
        self._charged = set()
        self._lock = threading.Lock()

    def bind_id(self, qid):  # kept for interface compatibility; attribution uses the meter context
        pass

    def get(self, question, default=None):
        qid = cost_meter.current_question()
        row = self.rows[qid]
        if row['question'] != question:
            raise ValueError('ID-bound question mismatch')
        plan = row.get('decomposed_questions')
        usage = (row.get('decomposition_metadata') or {}).get('usage')
        if not (isinstance(plan, list) and 1 <= len(plan) <= 4 and isinstance(usage, dict)):
            raise RuntimeError(f'frozen decomposition or its usage missing for {qid}; refusing a live remote call')
        with self._lock:
            first = qid not in self._charged
            self._charged.add(qid)
        if first:
            self.meter.add_external(
                qid, 'decomposition', 1, int(usage['prompt_tokens']), int(usage['completion_tokens']),
                source='frozen-record', model=(row.get('decomposition_metadata') or {}).get('model'))
        return plan


def build_cfg(dataset, llm_cache_dir):
    old = json.loads((OLD_RUN / dataset / 'runs/dense-egr/full/run-manifest.json').read_text())
    base = dict(old['base_config'])
    index_dir = SHARED / '02_indexs' / dataset
    base['save_dir'] = str(index_dir)
    base['llm_cache_dir'] = str(llm_cache_dir)
    seal = index_dir / 'SEALED.json'
    assert sha(seal) == old['index_manifest_sha256'], 'sealed index differs from the one used for the registered results'
    return {
        'dataset': dataset, 'base_config': base, 'index_root': str(index_dir / 'Qwen3.5-9B-AWQ-4bit_bge-m3'),
        'index_manifest': str(seal), 'index_manifest_sha256': old['index_manifest_sha256'],
        'model_identity': 'Qwen3.5-9B-AWQ-4bit', 'endpoint': 'http://127.0.0.1:9999/v1',
        'config_hash': old['config_hash'],
    }


def preflight():
    out = {}
    for name, url, expect in (('llm', 'http://127.0.0.1:9999/v1/models', 'Qwen3.5-9B-AWQ-4bit'),
                              ('embedding', 'http://127.0.0.1:12001/v1/models', 'bge-m3'),
                              ('reranker', 'http://127.0.0.1:12002/v1/models', 'bge-reranker-v2-m3')):
        with urllib.request.urlopen(url, timeout=20) as r:
            ids = [x['id'] for x in json.load(r)['data']]
        assert expect in ids, f'{name} model drift: {ids}'
        out[name] = {'endpoint': url.rsplit('/models', 1)[0], 'model': expect}
    req = urllib.request.Request('http://127.0.0.1:12030/tokenize', data=json.dumps(
        {'model': 'Qwen3.5-9B-AWQ-4bit', 'messages': [{'role': 'user', 'content': 'x'}], 'add_generation_prompt': True}).encode(),
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=20) as r:
        assert json.load(r)['count'] > 0
    out['tokenizer'] = {'endpoint': 'http://127.0.0.1:12030/tokenize', 'status': 'ok'}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dataset', required=True, choices=['hotpotqa', 'two_wiki', 'musique'])
    ap.add_argument('--arm', required=True, choices=list(ARMS))
    ap.add_argument('--stage', required=True, choices=['smoke-1', 'smoke-100', 'full'])
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--k-from', type=Path, help='dense-egr run root whose final context count defines K_q (native-matched)')
    ap.add_argument('--reuse-prefix', type=Path, help='audited smoke-100 root to copy (full only, after approval)')
    ap.add_argument('--workers', type=int, default=10)
    a = ap.parse_args()
    out = a.output.resolve()
    out.relative_to(EXP.resolve())
    if a.arm == 'native-matched' and not a.k_from:
        ap.error('--k-from is required for native-matched')
    n = {'smoke-1': 1, 'smoke-100': 100, 'full': 1000}[a.stage]

    # Gold-blind runtime view: id/question only; plans come from the frozen decomposition fields.
    full_rows = read_rows(SHARED / '00_1000_query' / f'{a.dataset}.jsonl')
    assert len(full_rows) == 1000 and len({r['id'] for r in full_rows}) == 1000
    plans = {r['id']: {'question': r['question'], 'decomposed_questions': r.get('decomposed_questions'),
                       'decomposition_metadata': r.get('decomposition_metadata')} for r in full_rows}
    rows = [{'id': r['id'], 'question': r['question']} for r in full_rows][:n]
    ids_hash = hashlib.sha256('\n'.join(r['id'] for r in rows).encode()).hexdigest()

    budgets = {}
    if a.arm == 'native-matched':
        for r in rows:
            item = json.loads((a.k_from / 'items' / (key(r['id']) + '.json')).read_text())
            assert item['status'] == 'success' and item['id'] == r['id']
            budgets[r['id']] = len(dict.fromkeys(item['context_ids']))
    pre = preflight()

    items_dir = out / 'items'
    items_dir.mkdir(parents=True, exist_ok=True)
    if a.stage == 'full' and a.reuse_prefix:
        for r in rows[:100]:
            src = a.reuse_prefix / 'items' / (key(r['id']) + '.json')
            dst = items_dir / src.name
            if not dst.exists():
                shutil.copy2(src, dst)
            assert sha(src) == sha(dst)
    meter = cost_meter.Meter(f'{a.dataset}/{a.arm}').install()

    from factory import create  # noqa: E402
    cfg = build_cfg(a.dataset, out / 'llm-cache-unused')
    switches = ARMS[a.arm]
    rag, evidence = create(cfg=cfg, switches={'dense_enabled': switches['dense_enabled'], 'egr_enabled': False}, output_root=str(out))
    assert rag.global_config.qa_top_k == 5
    if switches['egr_enabled']:
        rag.global_config.egr_subqueries = FrozenPlans(plans, meter)
        rag.global_config.egr_enabled = True
    # Every request is a real request: bypass the response cache for QA, fact filtering and EGR alike.
    qa = rag.qa_llm
    raw_infer = qa.infer

    def uncached_infer(*args, **kwargs):
        kwargs['bypass_cache'] = True
        return raw_infer(*args, **kwargs)

    qa.infer = uncached_infer
    if rag.rerank_filter is not None:
        rag.rerank_filter.llm_infer_fn = uncached_infer
    # One DCS candidate computation per question.
    memo_lock = threading.Lock()
    memo = {}
    raw_get = rag._get_qa_passages

    def memo_get(solution):
        k = (cost_meter.current_question(), solution.question)
        with memo_lock:
            if k in memo:
                return memo[k]
        value = raw_get(solution)
        with memo_lock:
            memo[k] = value
        return value

    rag._get_qa_passages = memo_get

    startup_unattributed = meter.unattributed_calls
    meter.unattributed_calls = 0
    from hipporag.utils.misc_utils import QuerySolution, compute_mdhash_id  # noqa: E402
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    src_tree = subprocess.check_output(['git', 'rev-parse', 'HEAD:src'], cwd=ROOT, text=True).strip()
    manifest = {
        'schema': 'aligned-main-hipporag-v1', 'dataset': a.dataset, 'arm': a.arm, 'stage': a.stage, 'requested': n,
        'ordered_ids_sha256': ids_hash, 'workers': a.workers, 'switches': switches, 'preflight': pre, 'index': evidence,
        'index_manifest_sha256': cfg['index_manifest_sha256'], 'config_hash': cfg['config_hash'],
        'source_commit': commit, 'src_tree': src_tree, 'k_from': str(a.k_from) if a.k_from else None,
        'reuse_prefix': str(a.reuse_prefix) if a.reuse_prefix else None,
        'cost_scope': 'full online pipeline: every embedding/reranker/LLM HTTP request, per question; cache and native-top20 reuse disabled',
        'gold_loaded': False, 'gold_exposed_to_models': False, 'gold_used_for_runtime_decisions': False,
        'status': 'running', 'started': time.time(),
    }
    atomic(out / 'run-manifest.json', manifest)

    contract = hashlib.sha256(json.dumps({'arm': a.arm, 'ids': ids_hash, 'cfg': cfg['config_hash'], 'src': src_tree,
                                          'k': a.k_from and str(a.k_from)}, sort_keys=True).encode()).hexdigest()

    def one(row):
        qid, question = row['id'], row['question']
        with meter.question(qid):
            started = time.monotonic()
            if a.arm == 'native-matched':
                k = budgets[qid]
                sol = rag.retrieve([question], num_to_retrieve=max(20, k))[0]
                initial = list(sol.docs[:k])
                assert len(initial) == k
                answers, raw, meta = rag._native_qa([QuerySolution(question=question, docs=initial)])
                final_docs = initial
            else:
                sol = rag.retrieve([question], num_to_retrieve=20)[0]
                initial = list(memo_get(sol)) if switches['dense_enabled'] else list(sol.docs[:5])
                answers, raw, meta = rag.qa([sol])
                routed = switches['egr_enabled'] and meta[0].get('egr_chain_called')
                final_docs = list(answers[0].docs) if routed else initial
            elapsed = time.monotonic() - started
        cost = meter.take(qid)
        assert cost['usage_missing'] == 0 and cost['failed_calls'] == 0, f'cost audit failure for {qid}: {cost["usage_missing"]} missing, {cost["failed_calls"]} failed'
        with memo_lock:
            memo.pop((qid, question), None)
        record = {
            'status': 'success', 'id': qid, 'question': question, 'answer': answers[0].answer, 'arm': a.arm,
            'final_k': len(dict.fromkeys(compute_mdhash_id(p, prefix='chunk-') for p in final_docs)),
            'initial_context_ids': [compute_mdhash_id(p, prefix='chunk-') for p in initial],
            'context_ids': [compute_mdhash_id(p, prefix='chunk-') for p in final_docs],
            'budget_k': budgets.get(qid), 'raw': raw[0], 'metadata': meta[0], 'trace': answers[0].qa_trace,
            'elapsed_seconds': elapsed, 'cost': cost, 'contract': contract, 'gold_exposed_to_models': False,
        }
        atomic(items_dir / (key(qid) + '.json'), record)

    def attempt(row):
        path = items_dir / (key(row['id']) + '.json')
        if path.exists():
            prior = json.loads(path.read_text())
            if prior.get('status') == 'success' and prior.get('id') == row['id']:
                return None
        try:
            one(row)
            return None
        except Exception as e:  # noqa: BLE001
            import traceback
            atomic(out / 'failures' / (key(row['id']) + '.json'),
                   {'id': row['id'], 'error': type(e).__name__, 'message': str(e), 'traceback': traceback.format_exc()})
            return row['id']

    failed = []
    try:
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            failed = [x for x in pool.map(attempt, rows) if x]
        manifest['failed_ids'] = failed
        if failed:
            raise RuntimeError(f'{len(failed)} items failed; inspect failures/')
        done = [json.loads(p.read_text()) for p in items_dir.glob('*.json')]
        assert len(done) == n and {d['id'] for d in done} == {r['id'] for r in rows}
        manifest.update(status='complete', completed=len(done),
                        cost_totals=cost_meter.summarize([d['cost'] for d in done]),
                        startup_unattributed_calls=startup_unattributed,
                        question_phase_unattributed_calls=meter.unattributed_calls)
        assert meter.unattributed_calls == 0, 'metered requests outside any question context'
    except Exception as e:  # noqa: BLE001
        manifest.update(status='failed', error=repr(e))
        raise
    finally:
        manifest['ended'] = time.time()
        atomic(out / 'run-manifest.json', manifest)
        if hasattr(rag, 'close'):
            rag.close()


if __name__ == '__main__':
    main()
