"""Offline-only metric collection for finalized review supplement records.
Gold is loaded here, never by the runtime. Smoke-1 scores are diagnostic only.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import statistics
from review_supplement import OWNER, SEALED, atomic, digest, hid, item_path, read, sha
from score_generic import em, f1


def compare(left, right):
    """Match the frozen paper evaluator's RNG/quantile semantics exactly."""
    import numpy as np
    if not left or set(left) != set(right): raise ValueError('same nonempty IDs required')
    ids=sorted(left); delta=np.array([right[k]-left[k] for k in ids],dtype=float)
    rng=np.random.default_rng(42)
    draws=np.concatenate([rng.choice(delta,(100,len(ids))).mean(1) for _ in range(100)])
    return {'n':len(ids),'baseline':float(np.mean(list(left.values()))),'candidate':float(np.mean(list(right.values()))),
        'delta':float(delta.mean()),'wins':int((delta>0).sum()),'ties':int((delta==0).sum()),'losses':int((delta<0).sum()),
        'bootstrap_95_ci':np.quantile(draws,[.025,.975]).tolist(),'seed':42,'bootstrap_samples':10000,
        'implementation':'numpy.default_rng / linear quantile; finalize_p0_inplace.bootstrap compatible'}


def evidence_metrics(ids, gold):
    if not gold: raise ValueError('empty official evidence')
    if len(ids) != len(set(ids)): raise ValueError('duplicate retrieved ids')
    out = {'e_r': len(set(ids) & gold)/len(gold), 'fcr': int(gold <= set(ids))}
    for k in (1, 2, 5, 10):
        out['recall_at_' + str(k)] = len(set(ids[:k]) & gold)/len(gold)
    rr = [i+1 for i, x in enumerate(ids[:10]) if x in gold]
    out['mrr_at_10'] = 1/min(rr) if rr else 0
    dcg = sum(1/math.log2(i+2) for i, x in enumerate(ids[:10]) if x in gold)
    ideal = sum(1/math.log2(i+2) for i in range(min(10,len(gold))))
    out['ndcg_at_10'] = dcg/ideal
    out['supporting_coverage_at_5'] = out['recall_at_5']
    out['full_support_at_5'] = int(gold <= set(ids[:5]))
    return out


def score(run):
    run.resolve().relative_to(OWNER.resolve())
    manifest = read(run/'run-manifest.json')
    if manifest['status'] != 'complete': raise ValueError('runtime incomplete')
    ids = manifest['requested_ids']
    items = [read(item_path(run, qid)) for qid in ids]
    if len(list((run/'items').glob('*.json'))) != len(ids) or len(set(ids)) != len(ids): raise ValueError('item accounting failed')
    for x, qid in zip(items, ids):
        if x['id'] != qid or x['status'] != 'success' or x['contract'] != manifest['contract']: raise ValueError('item contract mismatch')
    # Gold is accessed only after finalized outputs have been validated.
    gp = SEALED/'gold-evaluation-only.jsonl'
    gold = {r['id']:r for r in map(json.loads,gp.read_text().splitlines())}
    rows = []
    for item in items:
        g = gold[item['id']]
        evidence = {hid(v['title']+'\n'+v['text']) for v in g['gold_evidence']['evidence']}
        for arm, value in item['variants'].items():
            rows.append({'id':item['id'],'arm':arm,'em':em(value['answer'],g['answers']),
                'token_f1':f1(value['answer'],g['answers']),
                **evidence_metrics(value['context_ids'],evidence),
                'initial_k':len(value['initial_context_ids']),'final_k':len(value['context_ids']),
                'initial_e_r':evidence_metrics(value['initial_context_ids'],evidence)['e_r'],
                'initial_fcr':int(evidence <= set(value['initial_context_ids'])),
                'usage':value['usage'],'cached_native_usage':value.get('cached_native_usage'),
                'context_chars':value['context_chars'],'routed':item['routed']})
    summaries = {}
    fields = ['em','token_f1','e_r','fcr','recall_at_1','recall_at_2','recall_at_5','recall_at_10',
              'mrr_at_10','ndcg_at_10','supporting_coverage_at_5','full_support_at_5',
              'initial_k','final_k','initial_e_r','initial_fcr','context_chars','routed']
    for arm in sorted({x['arm'] for x in rows}):
        armrows = [r for r in rows if r['arm']==arm]
        summaries[arm] = {'n':len(armrows),**{k:statistics.mean(r[k] for r in armrows) for k in fields},
            'new_qa_usage':{k:sum(r['usage'][k] for r in armrows) for k in ('calls','prompt_tokens','completion_tokens','cache_hits','new_api_calls','new_api_prompt_tokens','new_api_completion_tokens')},
            'usage_semantics':'calls/tokens include cache logical usage; new_api_* exclude cache hits',
            'cached_native_calls':sum(r['cached_native_usage'] is not None for r in armrows),
            'cached_native_prompt_tokens':sum((r['cached_native_usage'] or {}).get('prompt_tokens',0) for r in armrows),
            'cached_native_completion_tokens':sum((r['cached_native_usage'] or {}).get('completion_tokens',0) for r in armrows)}
    lat=sorted(x['elapsed_seconds'] for x in items)
    pairs={}
    for left,right in [('egr-no-verifier','egr'),('dense-rerank5','dcs'),('native-matched','dcs')]:
        if left in summaries and right in summaries:
            l={x['id']:x['em'] for x in rows if x['arm']==left}; r={x['id']:x['em'] for x in rows if x['arm']==right}
            pairs[left+' -> '+right] = compare(l,r) if len(ids)>=100 else {'n':len(ids),'delta':statistics.mean(r[k]-l[k] for k in l),
                'bootstrap_95_ci':None,'reason':'smoke-1 startup only; no inferential CI'}
    result = {'dataset':'hotpotqa','stage':manifest['stage'],'diagnostic_only':manifest['stage']=='smoke-1' or manifest['diagnostic_force_repair'],
        'requested':len(ids),'completed':len(items),'failed':0,'duplicate':0,'summary':summaries,'pairs':pairs,
        'p50_seconds':statistics.median(lat),'p95_seconds':lat[max(0,math.ceil(.95*len(lat))-1)],
        'cost_scope':manifest['cost_scope'],'gold_sha256':sha(gp),'run_manifest_sha256':sha(run/'run-manifest.json'),
        'runtime_gold_isolation':'allowlisted projection; scoring only after closed success artifacts',
        'coverage':[x['coverage'] for x in items],
        'resource_calls':[e for x in items for e in x.get('resource_calls',[])],
        'unavailable':{'reranker_tokens':'N/A only when actual rerank response has no usage; inspect resource_calls',
            'semantic_binding_accuracy':'N/A: no independent entailment labels',
            'production_end_to_end_latency':'N/A: initial retrieval/decomposition/Native QA reused'},
        'actual_new_usage':manifest['per_item_usage']}
    atomic(run/'offline-metrics.json',result)
    atomic(run/'offline-items.json',rows)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return result


def compare_existing(a):
    """Explicit historical/frozen comparison, no new model calls or mutable outputs."""
    left, right = a.baseline.resolve(), a.candidate.resolve()
    def load(path):
        data={}; hashes={}
        for p in sorted(path.glob('*.json')):
            x=read(p)
            if x['id'] in data: raise ValueError('duplicate ID')
            data[x['id']]=x; hashes[p.name]=sha(p)
        return data,hashes
    l,lh=load(left);r,rh=load(right)
    if not l or set(l)!=set(r): raise ValueError('paired items must have identical nonempty IDs')
    gp = SEALED/'gold-evaluation-only.jsonl'
    gold = {r['id']:r for r in map(json.loads,gp.read_text().splitlines())}
    le={k:em(x['answer'],gold[k]['answers']) for k,x in l.items()}
    re={k:em(x['answer'],gold[k]['answers']) for k,x in r.items()}
    lf={k:f1(x['answer'],gold[k]['answers']) for k,x in l.items()}
    rf={k:f1(x['answer'],gold[k]['answers']) for k,x in r.items()}
    if load(left)[1]!=lh or load(right)[1]!=rh: raise ValueError('input changed while scoring')
    result={'dataset':'hotpotqa','n':len(l),'baseline_root':str(left),'candidate_root':str(right),
        'baseline_items_hash':digest(lh),'candidate_items_hash':digest(rh),'gold_sha256':sha(gp),
        'em':compare(le,re),'token_f1':compare(lf,rf),
        'comparison_validity':a.validity,
        'causal_limit':'ID pairing alone does not establish equal budget, source, or retrieval snapshot',
        'model_calls':0}
    dest=OWNER/a.name/'paired-existing.json'
    if dest.exists(): raise ValueError('new comparison name required')
    atomic(dest,result); print(dest)


def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('score');s.add_argument('--run',type=Path,required=True)
    c=sub.add_parser('compare-existing');c.add_argument('--baseline',type=Path,required=True);c.add_argument('--candidate',type=Path,required=True)
    c.add_argument('--name',required=True);c.add_argument('--validity',required=True,help='Explicit snapshot/budget limitations, never inferred from same IDs')
    a=p.parse_args();score(a.run) if a.command=='score' else compare_existing(a)
if __name__=='__main__':main()
