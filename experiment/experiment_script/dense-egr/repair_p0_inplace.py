"""Operator-authorized selective in-place repair. Inputs are Gold-blind, backups immutable.
Canonical: cached Native20, cached ID-bound plans, one frozen complete Dense5 selection,
one initial answer per evidence snapshot. Never select or rerun using Gold scores.
"""
import argparse, concurrent.futures, hashlib, json, os, shutil, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
A = ROOT / 'experiment/sealed/full1000-three-datasets-v1'
ARMS = ['native5', 'dense', 'egr', 'dense-egr', 'full-chain', 'egr-no-retrieval', 'k1', 'k5', 'b1', 'b3']
VERSION = 'p0-inplace-v1'


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def hid(t): return 'chunk-' + hashlib.md5(t.encode()).hexdigest()
def digest(x): return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def backup(p):
    p = Path(p)
    if p.exists():
        dest = A / 'p0-original-backup' / p.relative_to(A)
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(p, dest); dest.chmod(0o444)


def atomic(p, x):
    p = Path(p)
    assert p.resolve().is_relative_to(A.resolve()), p
    parent = p.parent
    chain = []
    while parent != A and not os.access(parent, os.W_OK):
        chain.append(parent); parent = parent.parent
    for directory in reversed(chain):
        if directory.exists(): directory.chmod(0o755)
    p.parent.mkdir(parents=True, exist_ok=True)
    backup(p)
    temp = p.with_name(p.name + '.repair-tmp')
    with temp.open('w') as f:
        json.dump(x, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(temp, p)


def rows(path):
    out = {}
    for p in sorted(path.glob('*.json')):
        x = read(p); assert x['id'] not in out; out[x['id']] = (p, x)
    assert len(out) == 1000, (path, len(out))
    return out


def first_request(x):
    trace = x.get('trace') or x.get('egr', {}).get('egr', {}) or {}
    return next((e for e in trace.get('events', []) if e.get('kind') == 'joint_request'), None)


def trace_plan(x):
    e = first_request(x)
    if not e: return None
    text = e['messages'][0]['content']; marker = 'Input JSON:\n'
    try: return json.JSONDecoder().raw_decode(text.split(marker, 1)[1])[0]['sub_queries']
    except (ValueError, KeyError, IndexError): return None


def native_answer(x):
    return x.get('metadata', {}).get('native_answer', x.get('baseline_answer', x['answer']))


def compatible(x, ids, plan, answer, arm):
    if x.get('initial_context_ids') != ids: return False
    if arm in ['native5', 'dense']: return x['context_ids'] == ids and x['answer'] == answer
    if native_answer(x) != answer: return False
    e = first_request(x)
    routed = x.get('metadata', {}).get('egr_chain_called', x.get('routed', False))
    if routed and (not e or e.get('context_ids') != ids or trace_plan(x) != plan): return False
    if not routed and arm == 'full-chain': return False
    return True


def prepare():
    # Explicit authorization allows modifying result files only, never index or source data.
    A.chmod(0o755)
    for ds in ['hotpotqa', 'two_wiki', 'musique']:
        source = ROOT / 'experiment/shared/00_1000_query' / (ds + '.jsonl')
        projection = []
        for line in source.open():
            r = json.loads(line); c = r['native_top20_cache']; v = c['result']
            assert c['id'] == r['id'] and v['question'] == r['question'] and len(v['docs']) == 20
            assert digest(v) == c['sha256']
            assert 1 <= len(r['decomposed_questions']) <= 4
            projection.append({'id': r['id'], 'question': r['question'], 'native20': v['docs'],
                'plans': r['decomposed_questions'], 'plan_metadata': r['decomposition_metadata'],
                'native_cache_sha256': c['sha256'], 'native_cache_identity': c['identity']})
        assert len(projection) == len({r['id'] for r in projection}) == 1000
        target = A / ds / 'p0-repair-input.json'
        value = {'source_sha256': sha(source), 'rows': projection, 'gold_projected': False}
        if target.exists(): assert read(target) == value
        else: atomic(target, value)
        # Write a standard ID-bound plan file, without changing the frozen original cache.
        plans = A / ds / 'p0-cached-plans.json'
        value = {'by_id': {r['id']: {'question': r['question'], 'decomposed_questions': r['plans']} for r in projection}}
        if plans.exists(): assert read(plans) == value
        else: atomic(plans, value)
    atomic(A / 'p0-repair-authorization.json', {'version': VERSION, 'stage': 'full',
        'human_authorized_gate_skip': True, 'instruction': '直接授权full；使用缓存top20和缓存分解；仅修不一致题；覆盖原目录，不建立新结果目录',
        'backup': 'p0-original-backup', 'datasets': ['hotpotqa', 'two_wiki', 'musique'], 'arms': ARMS,
        'runtime_gold': 'allowlisted projection only', 'source_baseline': 'f8376c40beb2b3d43f64f99f44544425a5c6578e'})


def execute(ds, workers):
    from factory import create
    from budget import BudgetedLLM
    from controls import egr_control
    from hipporag.egr_gate import decide
    from hipporag.egr_adapter import run_chain
    from hipporag.utils.misc_utils import QuerySolution
    root = A / ds; inp = read(root / 'p0-repair-input.json')['rows']; byid = {r['id']: r for r in inp}
    cfg = read(root / 'runs/egr/run-manifest.json'); cfg['subqueries'] = str(root / 'p0-cached-plans.json')
    assert sha(cfg['index_manifest']) == cfg['index_manifest_sha256']
    for endpoint in [cfg['endpoint'], cfg['base_config']['embedding_base_url'], cfg['base_config']['reranker_base_url']]:
        from urllib.parse import urlparse
        assert urlparse(endpoint).hostname in ('localhost', '127.0.0.1', '::1')
    rag, preflight = create(cfg=cfg, switches={'dense_enabled': True, 'egr_enabled': True}, output_root=str(root / 'p0-repair-cache'))
    guard = BudgetedLLM(rag.qa_llm, 60000); rag.qa_llm = guard
    rg = BudgetedLLM(rag.extraction_llm, 30000)
    if rag.rerank_filter is not None: rag.rerank_filter.llm_infer_fn = rg.infer
    allrows = {arm: rows(root / 'runs' / arm / 'items') for arm in ARMS}
    # Prefer old result with cached Native20 provenance, then matching native baseline.
    extra = {}
    for label, path in [('native-matched', A / 'native-prefix-repair-v1' / ds / 'native-matched/items'),
                        ('dcs', A / 'native-prefix-repair-v1' / ds / 'dcs/items'),
                        ('native10', A / 'native-controls-v2' / ds / 'full/native10/items'),
                        ('matched', A / 'native-controls-v2' / ds / 'full/native-matched/items')]:
        if path.exists(): extra[label] = rows(path)
    paired = rows(root / 'frozen-egr/items')
    journal = root / 'p0-repair-journal.json'
    state = read(journal) if journal.exists() else {'version': VERSION, 'dataset': ds, 'status': 'running', 'arms': {}}
    previous_qa = state.get('qa_usage', {})
    previous_retrieval = state.get('retrieval_usage', {})
    def cumulative(guard, previous):
        current = guard.report()
        for key in ['attempted','completed','errors','prompt_tokens','completion_tokens']:
            current[key] += previous.get(key, 0)
        return current
    lock = threading.Lock(); active = 0; maxactive = 0
    def bounded_map(fn, iterable):
        # At most workers tasks in flight, rather than submit 1000 future owners.
        nonlocal active, maxactive
        def call(r):
            nonlocal active, maxactive
            with lock: active += 1; maxactive = max(maxactive, active)
            try: return fn(r)
            finally:
                with lock: active -= 1
        it = iter(iterable)
        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            pending = set()
            for _ in range(workers):
                r = next(it, None)
                if r is not None: pending.add(pool.submit(call, r))
            while pending:
                done, pending = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
                for f in done:
                    f.result()
                    r = next(it, None)
                    if r is not None: pending.add(pool.submit(call, r))
    def initial_answer(r, docs, dense):
        ids = list(map(hid, docs)); candidates = []
        preferred = ['dense', 'dense-egr'] if dense else ['native5', 'egr', 'egr-no-retrieval', 'k1', 'k5', 'b1', 'b3', 'full-chain']
        for name in preferred:
            p, x = allrows[name][r['id']]
            actual = first_request(x)
            if x.get('initial_context_ids') == ids and (not actual or actual['context_ids'] == ids):
                meta = x.get('metadata', {}); m = meta.get('native_metadata', meta)
                candidates.append((not bool(x.get('native_cache_hit')), name != ('dense' if dense else 'native5'), native_answer(x), m, str(p)))
        for name, rs in extra.items():
            p, x = rs[r['id']]
            if x.get('initial_context_ids', x['context_ids']) == ids and x['context_ids'] == ids:
                candidates.append((False, False, x['answer'], x.get('metadata', {}), str(p)))
        if candidates:
            chosen = sorted(candidates, key=lambda c: c[:2])[0]
            return {'answer': chosen[2], 'metadata': chosen[3], 'source': chosen[4], 'reused': True}
        ans, raw, meta = rag._native_qa([QuerySolution(question=r['question'], docs=docs)])
        return {'answer': ans[0].answer, 'metadata': meta[0], 'raw': raw[0], 'source': 'new-cached-context-qa', 'reused': False}
    def snapshot(r):
        p = root / 'p0-snapshots' / (hashlib.sha256(r['id'].encode()).hexdigest() + '.json')
        if p.exists():
            x = read(p); assert x['input_hash'] == digest(r); return
        native = r['native20'][:5]
        # Prefer a complete historical Dense selection with the canonical cached prefix.
        # Never use partially reconstructed prefix-repair Dense extras as complete Dense5.
        options = []
        for arm in ['dense', 'dense-egr']:
            oldpath, old = allrows[arm][r['id']]
            orig = A / 'p0-original-backup' / oldpath.relative_to(A)
            if orig.exists(): old = read(orig)
            ids = old['initial_context_ids']; e = first_request(old)
            if ids[:5] == list(map(hid, native)) and (not e or e['context_ids'] == ids):
                options.append((not bool(old.get('native_cache_hit')), arm != 'dense', oldpath, ids))
        if options:
            chosen = sorted(options, key=lambda c: c[:2])[0]
            # Passage texts come from the sealed store, never Gold selection.
            docs = [rag.chunk_embedding_store.get_row(k)['content'] for k in chosen[3]]
            dense_source = str(chosen[2])
        else:
            docs = rag._get_qa_passages(QuerySolution(question=r['question'], docs=native))
            dense_source = 'new-complete-dense30-rerank5'
        x = {'id': r['id'], 'question': r['question'], 'input_hash': digest(r), 'native20': r['native20'],
             'plans': r['plans'], 'dense_docs': docs, 'dense_source': dense_source, 'native': initial_answer(r, native, False),
             'dense': initial_answer(r, docs, True)}
        atomic(p, x)
    try:
        print(ds, 'freezing 1000 cached starts and complete Dense selections', flush=True)
        bounded_map(snapshot, inp)
        snaps = {r['id']: read(root / 'p0-snapshots' / (hashlib.sha256(r['id'].encode()).hexdigest() + '.json')) for r in inp}
        rag.global_config.dense_enabled = False
        for arm in ARMS:
            stats = {'reused': 0, 'repaired': 0, 'resumed': 0}; before = guard.report()
            k = 1 if arm == 'k1' else 5 if arm == 'k5' else 3
            off = 1 if arm == 'b1' else 3 if arm == 'b3' else 2
            def one(r):
                s = snaps[r['id']]; dense = arm in ['dense', 'dense-egr']
                docs = s['dense_docs'] if dense else s['native20'][:5]; ids = list(map(hid, docs))
                answer = s['dense' if dense else 'native']['answer']
                contract = digest({'snapshot': digest(s), 'arm': arm, 'k': k, 'offset': off, 'version': VERSION})
                p, x = allrows[arm][r['id']]
                if x.get('p0_repair', {}).get('contract') == contract:
                    assert x['status'] == 'success'
                    with lock: stats['resumed'] += 1
                    return
                if compatible(x, ids, r['plans'], answer, arm):
                    with lock: stats['reused'] += 1
                    return
                start = time.monotonic(); decision = decide(r['question'], answer, docs)
                if arm == 'full-chain':
                    from dataclasses import replace
                    decision = replace(decision, route_to_repair=True)
                routed = arm not in ['native5', 'dense'] and decision.route_to_repair
                # A valid paired default EGR result is another authoritative cached output.
                px = paired[r['id']][1] if arm == 'egr' else None
                if px and compatible(px, ids, r['plans'], answer, arm):
                    final_answer = px['answer']; final_ids = px['context_ids']; meta = px.get('egr', {})
                    trace = meta.get('egr'); raw = json.dumps(trace) if trace else ''; reused_chain = True
                elif routed:
                    rag.global_config.egr_subqueries.bind_id(r['id'])
                    sol, raw, meta = run_chain(rag, QuerySolution(question=r['question'], docs=list(docs)), docs)
                    final_answer = sol.answer; final_ids = list(map(hid, sol.docs)); trace = sol.qa_trace; reused_chain = False
                else:
                    final_answer = answer; final_ids = ids; trace = None; raw = s['dense' if dense else 'native'].get('raw', '')
                    meta = dict(s['dense' if dense else 'native']['metadata']); reused_chain = True
                meta.update(egr_chain_called=routed, egr_gate=decision.to_dict(), native_answer=answer,
                            native_metadata=s['dense' if dense else 'native']['metadata'])
                record = {'id': r['id'], 'question': r['question'], 'answer': final_answer, 'status': 'success',
                    'initial_context_ids': ids, 'context_ids': final_ids, 'final_k': len(final_ids),
                    'metadata': meta, 'trace': trace, 'raw': raw, 'elapsed_seconds': time.monotonic()-start,
                    'arm': arm, 'native_cache_hit': True, 'gold_exposed_to_models': False,
                    'p0_repair': {'version': VERSION, 'contract': contract, 'snapshot_hash': digest(s),
                        'plan_hash': digest(r['plans']), 'old_sha256': sha(p), 'chain_reused': reused_chain,
                        'initial_qa': 'reused frozen canonical answer', 'latency_scope': 'incremental repair only'}}
                atomic(p, record)
                allrows[arm][r['id']] = (p, record)
                with lock: stats['repaired'] += 1
            with egr_control(disable_gate=False, no_retrieval=arm=='egr-no-retrieval', bridge_top_k=k, budget_offset=off):
                bounded_map(one, inp)
            state['arms'][arm] = {**stats, 'usage_before': before, 'usage_after': guard.report()}
            atomic(journal, state); print(ds, arm, stats, guard.report(), flush=True)
        # Paired EGR must use the same repaired native answer and canonical plan, not rerun.
        for r in inp:
            s = snaps[r['id']]; p, old = paired[r['id']]; x = allrows['egr'][r['id']][1]
            ids = list(map(hid, s['native20'][:5])); answer = s['native']['answer']
            if compatible(old, ids, r['plans'], answer, 'egr') and old['answer']==x['answer'] and old['context_ids']==x['context_ids']: continue
            decision = decide(r['question'], answer, s['native20'][:5])
            record = {'id': r['id'], 'question': r['question'], 'answer': x['answer'], 'baseline_answer': answer,
                'initial_context_ids': ids, 'context_ids': x['context_ids'], 'gate': decision.to_dict(),
                'routed': decision.route_to_repair, 'egr': {'egr': x.get('trace')} if x.get('trace') else {},
                'status': 'success', 'repair_elapsed_seconds': 0, 'baseline_item_sha256': sha(allrows['native5'][r['id']][0]),
                'p0_repair': {'version': VERSION, 'copied_from': str(allrows['egr'][r['id']][0]), 'model_calls': 0}}
            atomic(p, record)
        state.update(status='complete', qa_usage=cumulative(guard, previous_qa), retrieval_usage=cumulative(rg, previous_retrieval), workers=workers,
                     verified_peak_concurrent_tasks=maxactive, preflight=preflight)
        atomic(journal, state)
    except BaseException as e:
        state.update(status='failed', error=repr(e), qa_usage=cumulative(guard, previous_qa), retrieval_usage=cumulative(rg, previous_retrieval)); atomic(journal, state); raise
    finally:
        if hasattr(rag, 'close'): rag.close()


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('mode', choices=['prepare', 'run'])
    p.add_argument('--dataset', choices=['hotpotqa', 'two_wiki', 'musique']); p.add_argument('--workers', type=int, default=10)
    a = p.parse_args()
    if a.mode == 'prepare': prepare()
    else: assert a.dataset; execute(a.dataset, a.workers)


if __name__ == '__main__': main()
