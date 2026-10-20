"""Frozen-start control experiments for the EGR ablation.

Every arm starts from the audited snapshot (Native answer + Native Top-5). Only
the requested post-gate stage runs, so differences are not confounded by a new
initial retrieval. Arms:
  egr              gate -> chain (+bridge retrieval) -> verifier   (reference)
  egr-no-retrieval gate -> chain, bridge retrieval disabled
  egr-no-verifier  gate -> chain (+bridge retrieval), verifier skipped
  always-repair    gate forced on for every question
  bridgegate       Native Top-5 + Dense Top5 (dense retrieval + rerank) -> EGR

No initial retrieval and no native QA are re-executed. Stage discipline mirrors
same_evidence.py: smoke-1 then smoke-100 with the same snapshot hash.
"""
from __future__ import annotations
import argparse, json, time
from pathlib import Path
from common import OUTPUT, atomic
from same_evidence import baseline_records, digest, item_path, read

ARMS = ('egr', 'egr-no-retrieval', 'egr-no-verifier', 'always-repair', 'bridgegate')


def merge_unique(base, extra):
    seen, out = set(), []
    for text in list(base) + list(extra):
        if text not in seen:
            seen.add(text); out.append(text)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--snapshot', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--site-manifest', type=Path, required=True)
    p.add_argument('--arm', choices=ARMS, required=True)
    p.add_argument('--stage', choices=['smoke-1', 'smoke-100'], required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--startup', type=Path)
    p.add_argument('--max-qa-calls', type=int, default=2000)
    p.add_argument('--max-retrieval-calls', type=int, default=2000)
    a = p.parse_args()

    snap = read(a.snapshot / 'snapshot-manifest.json')
    if digest(a.snapshot / 'items.jsonl') != snap['snapshot_sha256']:
        raise ValueError('snapshot tampered')
    rows = [json.loads(l) for l in (a.snapshot / 'items.jsonl').read_text().splitlines() if l.strip()]
    base, records = baseline_records(snap['baseline_root'], a.runtime)
    for e, (r, x, pth) in zip(rows, records):
        if e['id'] != r['id'] or digest(pth) != e['baseline_item_sha256'] or e['context_ids'] != x['initial_context_ids']:
            raise ValueError('baseline/snapshot mismatch')

    stage = a.stage
    selected = rows[:1] if stage == 'smoke-1' else rows
    if stage == 'smoke-100':
        if not a.startup:
            raise ValueError('smoke-1 evidence required')
        s = read(a.startup / 'manifest.json')
        if s['status'] != 'complete' or s['snapshot_sha256'] != snap['snapshot_sha256'] or s['arm'] != a.arm:
            raise ValueError('startup mismatch')

    cfg = read(a.site_manifest)
    for key in ('dataset', 'model_identity', 'index_manifest_sha256'):
        if cfg.get(key) != base.get(key):
            raise ValueError('site manifest differs from frozen baseline: ' + key)

    out = a.output
    out.resolve().relative_to(OUTPUT.resolve())
    if out.exists():
        raise ValueError('run output exists')

    from factory import create
    from budget import BudgetedLLM
    from hipporag.egr_gate import decide
    from hipporag.utils.misc_utils import QuerySolution, compute_mdhash_id
    import hipporag.egr_adapter as adapter
    from instrument import Meter

    rag, _ = create(cfg=cfg, switches={'dense_enabled': False, 'egr_enabled': True}, output_root=str(out))
    meter = Meter().patch(rag)
    guard = BudgetedLLM(rag.qa_llm, a.max_qa_calls)
    rag.qa_llm = guard
    if getattr(rag, 'rerank_filter', None) is not None:
        retrieval = BudgetedLLM(rag.extraction_llm, a.max_retrieval_calls)
        rag.rerank_filter.llm_infer_fn = retrieval.infer
    else:
        retrieval = None

    # Arm-specific behaviour, implemented without touching production modules.
    original_verify = adapter.verify_answer
    if a.arm == 'egr-no-verifier':
        adapter.verify_answer = lambda q, s, r, j, e: r
    from controls import egr_control
    control = egr_control(no_retrieval=(a.arm == 'egr-no-retrieval'))
    control.__enter__()

    out.mkdir(parents=True, exist_ok=True)
    run = {'schema': 'frozen-control-v1', 'arm': a.arm, 'stage': stage, 'status': 'running',
           'snapshot_sha256': snap['snapshot_sha256'], 'baseline_manifest_sha256': digest(snap['baseline_root'] + '/run-manifest.json'),
           'count': len(selected), 'dataset': base['dataset'], 'gold_used': False,
           'initial_evidence': 'frozen Native Top-5 + audited Native answer',
           'qa_call_bound': a.max_qa_calls, 'retrieval_call_bound': a.max_retrieval_calls}
    atomic(out / 'manifest.json', run)
    try:
        for e, (row, x, pth) in zip(selected, records):
            contexts = list(e['contexts'])
            if a.arm == 'bridgegate':
                ids, _ = rag.dense_passage_retrieval(e['question'])
                pool = [rag.chunk_embedding_store.get_row(rag.passage_node_keys[i])['content'] for i in ids[:cfg['base_config']['qa_dense_candidate_top_k']]]
                keep = rag.passage_reranker.rerank(e['question'], pool, cfg['base_config']['qa_dense_top_k'], strict=True)
                contexts = merge_unique(contexts, [pool[i] for i in keep])
            started = time.monotonic()
            routed = True if a.arm == 'always-repair' else decide(e['question'], x['answer'], contexts).route_to_repair
            if routed:
                sol = QuerySolution(question=e['question'], docs=list(contexts))
                result, _, _ = adapter.run_chain(rag, sol, contexts)
                answer, final_ids = result.answer, [compute_mdhash_id(t, prefix='chunk-') for t in result.docs]
            else:
                answer, final_ids = x['answer'], e['context_ids']
            record = {'id': e['id'], 'question': e['question'], 'answer': answer, 'baseline_answer': x['answer'],
                      'initial_context_ids': e['context_ids'], 'context_ids': final_ids,
                      'initial_k': len(contexts), 'final_k': len(final_ids), 'routed': bool(routed),
                      'baseline_item_sha256': digest(pth), 'cost': meter.report(),
                      'elapsed_seconds': time.monotonic() - started}
            atomic(item_path(out, e['id']), record)
        if guard.errors or (retrieval and retrieval.errors):
            raise RuntimeError('usage/accounting error')
        run.update(status='complete', completed=len(selected))
    except BaseException as exc:
        run.update(status='failed', error=repr(exc)); raise
    finally:
        run['qa_usage'] = guard.report()
        run['retrieval_usage'] = retrieval.report() if retrieval else {'status': 'not_exposed'}
        run['cost_totals'] = meter.report()
        atomic(out / 'manifest.json', run)
        control.__exit__(None, None, None)
        adapter.verify_answer = original_verify
        if hasattr(rag, 'close'):
            rag.close()
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
