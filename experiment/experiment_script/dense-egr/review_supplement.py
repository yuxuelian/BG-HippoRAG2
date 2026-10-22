"""Review supplements, HotpotQA only, frozen starts and no production edits.

Dense control: one Dense30/rerank5 selection -> Dense-only, DCS, Native-Matched.
Verifier control: one gated chain -> paired answers before/after final verifier.
Only smoke-1 is authorized by the current operator. smoke-100 needs a separate
invocation; this entry deliberately has no full/overwrite shortcut.
"""
from __future__ import annotations
import argparse
import concurrent.futures
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
from urllib.parse import urlparse
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
OWNER = ROOT / 'experiment/experiment_results/dense-egr/review-supplement-20261022'
SEALED = ROOT / 'experiment/sealed/full1000-three-datasets-v1/hotpotqa'
VERSION = 'review-supplement-v1'


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x): return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def hid(text): return 'chunk-' + hashlib.md5(text.encode()).hexdigest()
def item_path(root, qid): return root / 'items' / (hashlib.sha256(qid.encode()).hexdigest() + '.json')


def atomic(path, obj):
    path = Path(path)
    if not path.resolve().is_relative_to(OWNER.resolve()):
        raise ValueError('output outside supplement workspace')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def assert_runtime(row):
    if set(row) != {'id', 'question', 'native20', 'plans', 'native_answer', 'native_usage', 'snapshot_sha256'}:
        raise ValueError('runtime projection not allowlisted')
    if len(row['native20']) != 20 or not 1 <= len(row['plans']) <= 4:
        raise ValueError('invalid canonical cached start')
    if len(set(row['native20'])) != 20:
        raise ValueError('duplicate Native cache passages')


def project_rows():
    source = read(SEALED / 'p0-repair-input.json')['rows']
    result = []
    for r in source:
        p = SEALED / 'p0-snapshots' / (hashlib.sha256(r['id'].encode()).hexdigest() + '.json')
        s = read(p)
        if s['id'] != r['id'] or s['question'] != r['question'] or s['native20'] != r['native20'] or s['plans'] != r['plans']:
            raise ValueError('canonical snapshot differs from runtime cache')
        usage = s['native']['metadata']
        if any(not isinstance(usage.get(k), int) for k in ('prompt_tokens', 'completion_tokens')):
            raise ValueError('cached Native QA usage missing')
        row = {'id': r['id'], 'question': r['question'], 'native20': s['native20'], 'plans': s['plans'],
               'native_answer': s['native']['answer'], 'native_usage': {k: usage[k] for k in ('prompt_tokens', 'completion_tokens')},
               'snapshot_sha256': sha(p)}
        assert_runtime(row); result.append(row)
    if len(result) != 1000 or len({r['id'] for r in result}) != 1000:
        raise ValueError('canonical 1000-item ordering required')
    return result


def reusable(path, contract, qid):
    if not path.exists(): return False
    x = read(path)
    if x.get('contract') != contract or x.get('id') != qid:
        raise ValueError('incompatible item exists; choose a new run-id')
    return x.get('status') == 'success'


class Calls:
    """Per-thread actual LLM usage, no global query lock and no fabricated tokens."""
    def __init__(self): self.local = threading.local()
    def start(self):
        self.local.events = []; self.local.resources = []; self.local.phase = 'runtime'
    def events(self): return list(self.local.events)
    def resources(self): return list(self.local.resources)
    def patch_resources(self, rag):
        # Capture each HTTP response in its query thread, not shared last_usage.
        create = rag.embedding_model.client.embeddings.create
        def embedding(*args, **kwargs):
            t = time.monotonic(); response = create(*args, **kwargs)
            usage = getattr(response, 'usage', None)
            tokens = getattr(usage, 'prompt_tokens', None)
            if not isinstance(tokens, int): raise ValueError('embedding response usage missing')
            self.local.resources.append({'component':'embedding','calls':1,'prompt_tokens':tokens,
                'elapsed_seconds':time.monotonic()-t})
            return response
        rag.embedding_model.client.embeddings.create = embedding
        post = rag.passage_reranker.client.post
        def reranker(*args, **kwargs):
            t = time.monotonic(); response = post(*args, **kwargs); response.raise_for_status()
            payload = response.json(); usage = payload.get('usage') or {}
            tokens = usage.get('prompt_tokens', usage.get('total_tokens'))
            self.local.resources.append({'component':'reranker','calls':1,
                'prompt_tokens':tokens if isinstance(tokens,int) else None,
                'elapsed_seconds':time.monotonic()-t,
                'usage_status':'reported' if isinstance(tokens,int) else 'API response has no token usage'})
            return response
        rag.passage_reranker.client.post = reranker
    def wrap(self, fn, component):
        def call(*args, **kwargs):
            t = time.monotonic()
            result = fn(*args, **kwargs)
            meta = result[1]
            if any(not isinstance(meta.get(k), int) or meta[k] < 0 for k in ('prompt_tokens', 'completion_tokens')):
                raise ValueError('actual model usage missing')
            self.local.events.append({'component': component, 'phase': self.local.phase,
                'prompt_tokens': meta['prompt_tokens'], 'completion_tokens': meta['completion_tokens'],
                'cache_hit': bool(result[2]), 'elapsed_seconds': time.monotonic() - t,
                'finish_reason': meta.get('finish_reason'), 'model': meta.get('model')})
            return result
        return call


def totals(events):
    uncached = [e for e in events if not e['cache_hit']]
    return {'calls': len(events), 'prompt_tokens': sum(e['prompt_tokens'] for e in events),
            'completion_tokens': sum(e['completion_tokens'] for e in events),
            'cache_hits': sum(e['cache_hit'] for e in events),
            'new_api_calls':len(uncached), 'new_api_prompt_tokens':sum(e['prompt_tokens'] for e in uncached),
            'new_api_completion_tokens':sum(e['completion_tokens'] for e in uncached)}


def dense_select(rag, question):
    ranks, scores = rag.dense_passage_retrieval(question)
    pool = [rag.chunk_embedding_store.get_row(rag.passage_node_keys[int(i)])['content'] for i in ranks[:30]]
    if len(pool) != 30 or len(set(pool)) != 30: raise ValueError('Dense30 incomplete')
    keep = list(rag.passage_reranker.rerank(question, pool, 5, strict=True))
    if len(keep) != 5 or len(set(map(int, keep))) != 5 or any(not 0 <= int(i) < 30 for i in keep):
        raise ValueError('invalid reranked indices')
    selected = [pool[int(i)] for i in keep]
    return selected, {'pool_ids': list(map(hid, pool)), 'pool_scores': [float(v) for v in scores[:30]],
        'reranked_indices': list(map(int, keep)), 'selected_ids': list(map(hid, selected)),
        'embedding_calls': 1 if question not in rag.query_to_embedding['passage'] else 0,
        'reranker_calls': 1, 'embedding_tokens': None, 'reranker_tokens': None,
        'token_unavailability': 'actual HTTP response usage captured separately in resource_calls; missing values are not zero'}


def bounded_map(fn, rows, workers):
    it = iter(rows)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        for _ in range(workers):
            row = next(it, None)
            if row is not None: pending.add(pool.submit(fn, row))
        while pending:
            done, pending = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
            for f in done:
                f.result()
                row = next(it, None)
                if row is not None: pending.add(pool.submit(fn, row))


def run(a):
    if Path(a.run_id).name != a.run_id or a.run_id in ('.', '..'): raise ValueError('unsafe run-id')
    rows = project_rows(); selected = rows[:1 if a.stage == 'smoke-1' else 100]
    cfg = read(SEALED / 'runs/egr/run-manifest.json')
    src_tree = subprocess.check_output(['git', 'rev-parse', 'HEAD:src'], cwd=ROOT, text=True).strip()
    if src_tree != cfg['src_tree']: raise ValueError('production src identity changed')
    if subprocess.check_output(['git', 'status', '--porcelain', '--', 'src'], cwd=ROOT, text=True).strip():
        raise ValueError('unfrozen production source')
    if sha(cfg['index_manifest']) != cfg['index_manifest_sha256']: raise ValueError('seal changed')
    for endpoint, model in ((cfg['endpoint'], cfg['model_identity']),
                            (cfg['base_config']['embedding_base_url'], cfg['base_config']['embedding_model_name']),
                            (cfg['base_config']['reranker_base_url'], cfg['base_config']['reranker_model_name'])):
        if urlparse(endpoint).hostname not in ('127.0.0.1', 'localhost', '::1'): raise ValueError('loopback services only')
        # Disable redirect-following: a local preflight must not contact another host.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs): return None
        with urllib.request.build_opener(NoRedirect).open(endpoint.rstrip('/') + '/models', timeout=20) as f:
            ids = [x['id'] for x in json.load(f)['data']]
        if model not in ids: raise ValueError('live model mismatch: ' + model)
    available = next(int(l.split()[1]) * 1024 for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:'))
    if available < 5 * 1024**3: raise RuntimeError('less than 5GiB available; do not compete with existing experiments')
    out = OWNER / a.run_id / a.arm / a.stage
    if a.diagnostic_force_repair and a.arm != 'egr-verifier-pair': raise ValueError('force diagnostic only applies to EGR')
    dependencies = {name: sha(Path(__file__).parent/name) for name in
                    ('review_supplement.py', 'factory.py', 'budget.py', 'controls.py')}
    contract = digest({'version': VERSION, 'dependencies': dependencies, 'arm': a.arm,
        'diagnostic': a.diagnostic_force_repair, 'source': src_tree, 'runtime': digest(rows),
        'index': cfg['index_manifest_sha256'], 'config': cfg['base_config'], 'model': cfg['model_identity']})
    if a.stage == 'smoke-100':
        startup = read(out.parent / 'smoke-1/run-manifest.json')
        if startup['status'] != 'complete' or startup['contract'] != contract: raise ValueError('matching smoke-1 required')
    mp = out / 'run-manifest.json'
    if mp.exists() and read(mp)['contract'] != contract: raise ValueError('incompatible output root')
    manifest = {'schema': VERSION, 'contract': contract, 'stage': a.stage, 'arm': a.arm, 'status': 'running',
        'dataset': 'hotpotqa', 'requested': len(selected), 'workers': a.workers, 'instances': 1,
        'ordered_id_sha256': digest([r['id'] for r in rows]), 'requested_ids': [r['id'] for r in selected],
        'runtime_sha256': digest(rows), 'source_commit': subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
        'src_tree': src_tree, 'script_sha256': sha(__file__), 'dependencies': dependencies,
        'index_manifest_sha256': cfg['index_manifest_sha256'],
        'index_root': cfg['index_root'], 'model': cfg['model_identity'], 'endpoint': cfg['endpoint'],
        'base_config': cfg['base_config'], 'diagnostic_force_repair': a.diagnostic_force_repair,
        'gold_exposed_to_models': False, 'gold_used_for_runtime_decisions': False,
        'cost_scope': 'new model calls plus separately identified cached Native QA; not end-to-end production latency',
        'call_bound_per_item': {'qa': 40, 'retrieval_llm': 20}, 'retries': 0,
        'thinking': False, 'max_output_tokens': cfg['base_config']['egr_answer_tokens'],
        'minimum_available_before_load': available, 'output_root': str(out)}
    atomic(mp, manifest)
    cfg = copy.deepcopy(cfg)
    cfg['base_config']['llm_cache_dir'] = str(out / 'producer-cache')
    cfg['subqueries'] = str(SEALED / 'p0-cached-plans.json')
    from factory import create
    from budget import BudgetedLLM
    from hipporag.egr_gate import decide
    from hipporag.utils.misc_utils import QuerySolution
    from controls import egr_control
    import hipporag.egr_adapter as adapter
    meter = Calls(); captured = threading.local()
    old_verify = adapter.verify_answer
    def capture_verify(question, plans, result, judge, events):
        captured.before = {'answer': result['answer'], 'context_ids': [p.id for p in result['context']], 'status': result['status']}
        meter.local.phase = 'final_verifier'
        try: return old_verify(question, plans, result, judge, events)
        finally: meter.local.phase = 'runtime'
    rag = None
    try:
        rag, evidence = create(cfg=cfg, switches={'dense_enabled': False, 'egr_enabled': True}, output_root=str(out))
        guard = BudgetedLLM(rag.qa_llm, 40 * len(selected)); guard.infer = meter.wrap(guard.infer, 'qa'); rag.qa_llm = guard
        rg = BudgetedLLM(rag.extraction_llm, 20 * len(selected)); rg.infer = meter.wrap(rg.infer, 'retrieval_llm')
        if rag.rerank_filter is not None: rag.rerank_filter.llm_infer_fn = rg.infer
        meter.patch_resources(rag)
        adapter.verify_answer = capture_verify
        active = 0; peak = 0; lock = threading.Lock()
        def one(row):
            nonlocal active, peak
            p = item_path(out, row['id'])
            if reusable(p, contract, row['id']): return
            with lock: active += 1; peak = max(peak, active)
            try:
                assert_runtime(row); meter.start(); captured.before = None
                rag.global_config.egr_subqueries.bind_id(row['id'])
                start = time.monotonic(); docs = row['native20'][:5]; initial_ids = list(map(hid, docs)); variants = {}
                retrieval = None; trace = None; routed = False
                if a.arm == 'dense-rerank5':
                    dense, retrieval = dense_select(rag, row['question'])
                    merged = list(dict.fromkeys(docs + dense)); matched = row['native20'][:len(merged)]
                    for name, context in [('dense-rerank5', dense), ('dcs', merged), ('native-matched', matched)]:
                        before = len(meter.events()); t = time.monotonic()
                        answers, raw, meta = rag._native_qa([QuerySolution(question=row['question'], docs=list(context))])
                        ids = list(map(hid, context))
                        variants[name] = {'answer': answers[0].answer, 'initial_context_ids': ids, 'context_ids': ids,
                            'context_chars': sum(map(len, context)), 'usage': totals(meter.events()[before:]),
                            'elapsed_seconds': time.monotonic()-t, 'metadata': meta[0], 'raw': raw[0]}
                    if variants['dcs']['initial_context_ids'][:5] != initial_ids: raise ValueError('DCS prefix changed')
                    if len(merged) != len(matched): raise ValueError('matched size changed')
                    coverage = {'dense_selection': True, 'gate': False, 'chain': False, 'verifier': False}
                else:
                    decision = decide(row['question'], row['native_answer'], docs)
                    routed = decision.route_to_repair or a.diagnostic_force_repair
                    if routed:
                        sol, _, _ = adapter.run_chain(rag, QuerySolution(question=row['question'], docs=list(docs)), docs)
                        final_ids = list(map(hid, sol.docs)); trace = sol.qa_trace
                        if captured.before is None: raise ValueError('no verifier boundary captured')
                        if captured.before['context_ids'] != final_ids: raise ValueError('verifier unexpectedly changed evidence')
                        candidate = captured.before['answer']; answer = sol.answer
                    else:
                        candidate = answer = row['native_answer']; final_ids = initial_ids
                    for name, answer_value in [('egr', answer), ('egr-no-verifier', candidate)]:
                        events = [e for e in meter.events() if name != 'egr-no-verifier' or e['phase'] != 'final_verifier']
                        variants[name] = {'answer': answer_value, 'initial_context_ids': initial_ids,
                            'context_ids': final_ids, 'usage': totals([e for e in events if e['component']=='qa']),
                            'context_chars': sum(len(rag.chunk_embedding_store.get_row(i)['content']) for i in final_ids),
                            'cached_native_usage': row['native_usage'], 'cached_native_calls': 1,
                            'cost_semantics': 'paired branch; common chain reused, verifier calls excluded only from disabled branch'}
                    kinds = [e.get('kind') for e in (trace or {}).get('events', [])]
                    coverage = {'dense_selection': False, 'gate': True, 'chain': routed,
                        'verifier': any(e['phase']=='final_verifier' for e in meter.events()),
                        'bridge_retrieval': any(e['component']=='retrieval_llm' for e in meter.events()),
                        'trace_event_kinds': kinds}
                record = {'id': row['id'], 'question': row['question'], 'status': 'success', 'contract': contract,
                    'variants': variants, 'retrieval': retrieval, 'routed': routed, 'trace': trace,
                    'coverage': coverage, 'model_calls': meter.events(), 'resource_calls': meter.resources(),
                    'usage': totals(meter.events()),
                    'elapsed_seconds': time.monotonic()-start, 'snapshot_sha256': row['snapshot_sha256'],
                    'diagnostic_only': a.diagnostic_force_repair, 'gold_exposed_to_models': False,
                    'gold_used_for_runtime_decisions': False}
                atomic(p, record)
            except BaseException as exc:
                atomic(out/'failures'/p.name, {'id':row['id'],'error':repr(exc),'status':'failed'}); raise
            finally:
                with lock: active -= 1
        with egr_control(): bounded_map(one, selected, a.workers)
        items = [read(item_path(out, r['id'])) for r in selected]
        if guard.errors or rg.errors: raise ValueError('LLM usage or inference errors; fail closed')
        if any(x['status'] != 'success' or x['contract'] != contract for x in items): raise ValueError('incomplete items')
        manifest.update(status='complete', completed=len(items), failed=0, duplicate=0, actual_peak_queries=peak,
            qa_usage=guard.report(), retrieval_usage=rg.report(), preflight=evidence,
            per_item_usage=totals([e for x in items for e in x['model_calls']]))
        atomic(out/'closed.json', {'status':'complete','ids':[x['id'] for x in items],'contract':contract})
    except BaseException as exc:
        manifest.update(status='failed',error=repr(exc)); raise
    finally:
        adapter.verify_answer = old_verify
        atomic(mp, manifest)
        if rag is not None and hasattr(rag,'close'): rag.close()
    print(out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--arm', choices=['dense-rerank5','egr-verifier-pair'], required=True)
    p.add_argument('--stage', choices=['smoke-1','smoke-100'], required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--workers', type=int, default=10)
    p.add_argument('--diagnostic-force-repair', action='store_true')
    a=p.parse_args()
    if a.workers < 1: p.error('positive worker count required')
    run(a)

if __name__ == '__main__': main()
