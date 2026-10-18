#!/usr/bin/env python3
"""Offline paired A-D report, frozen direct QA/judge results read only."""
import json,hashlib
from pathlib import Path
import numpy as np
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir());BASE=ROOT/'experiment/experiment_results';J=BASE/'semantic-metrics-v2';OUT=BASE/'dsrr-token-optimization-report';OUT.mkdir(exist_ok=True)
def load(p):return json.loads(p.read_text())
old=load(J/'native5-forced-dsrr-20261018-v4-smoke-100/all-items.json');groups={'direct':[x for x in old if x['arm']=='C000'],'original':[x for x in old if x['arm']=='FORCED']}
for a in 'ABCD':groups[a]=load(J/f'dsrr-token-opt-{a}-20261018-v1-smoke-100/all-items.json')
bad={x['id'] for rows in groups.values() for x in rows if x['category']=='gold_conflict'};ids=sorted({x['id'] for x in old}-bad);stats={};changes={}
for a,rows in groups.items():
 runtime=BASE/('native5-forced-dsrr-20261018-v4' if a in ('direct','original') else f'dsrr-token-opt-{a}-20261018-v1')/'smoke-100';arm='C000' if a=='direct' else 'FORCED';s=load(runtime/'summary-100.json')['arms'][arm];by={x['id']:x for x in rows};assert len(by)==100
 items={p.stem:load(p) for p in (runtime/arm/'items').glob('*.json')};assert len(items)==100
 er=[]
 for id,x in items.items():
  baseitem=load(BASE/'native5-forced-dsrr-20261018-v4/smoke-100/C000/items'/f'{id}.json');assert x['initial_context_ids']==baseitem['initial_context_ids']
  assert x['status']=='success'
  er.append(by[id]['gold_context_recall_final'])
 score=np.array([by[id]['semantic_score'] for id in ids]);rng=np.random.default_rng(42);ref=np.array([{x['id']:x for x in groups['direct']}[id]['semantic_score'] for id in ids]);delta=score-ref;ci=np.quantile(delta[rng.integers(0,len(ids),(10000,len(ids)))].mean(1),[.025,.975])
 stats[a]={'EM':s['ExactMatch'],'semantic_common':float(score.mean()),'common_n':len(ids),'delta_direct':float(delta.mean()),'delta_direct_ci95':ci.tolist(),'token':s['total_tokens'],'input_tokens':s['prompt_tokens'],'output_tokens':s['completion_tokens'],'calls':s['calls'],'gold_recall':sum(er)/100,'fcr':s['fcr'],'fallback':s['fallback'],'rescue_rounds':s['rescue_rounds'],'token_saving_vs_original':1-s['total_tokens']/655649,'token_multiple_direct':s['total_tokens']/121043,'judge_calls':sum(x.get('judge_called',False) for x in rows),'judge_tokens':sum(x.get('judge_usage',{}).get('total_tokens',0) for x in rows)}
 if a in 'ABCD' and len(a)==1:
  orig={x['id']:x for x in groups['original']};loss=[]
  for id in ids:
   if by[id]['semantic_score']<orig[id]['semantic_score']:
    x=items[id];loss.append({'id':id,'old_score':orig[id]['semantic_score'],'new_score':by[id]['semantic_score'],'judge_reason':by[id].get('reason'),'answer':x['answer'],'context_ids':x['context_ids'],'requests':[c['request'] for c in x['calls']]})
  changes[a]=loss
report={'excluded_gold_conflict_ids':sorted(bad),'stats':stats,'regressions':changes,'baseline_reuse':'read-only old runtime and semantic files; no calls','limitations':['common97 diagnostic semantics; Gold conflicts unresolved','same fixed prefix used for design evaluation, not independent test','fact/embedding overhead not fully included','C/D event working_context is pre-transport, real selected text is in requests']}
(OUT/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(stats,indent=2))
