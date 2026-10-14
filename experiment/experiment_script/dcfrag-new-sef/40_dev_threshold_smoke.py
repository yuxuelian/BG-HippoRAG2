#!/usr/bin/env python3
"""Developer-only QA threshold sensitivity; no test questions, no DCD calls.
Candidates are validation gold+weak-negative pairs, not retrieved Native pools.
No hardcoded final threshold is promoted by this diagnostic.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib,json,os
from pathlib import Path
import time
import requests
import numpy as np
from qa_answer_protocol import extract_final_answer

HERE=Path(__file__).resolve().parent
# Execute only an experiment-owned copy of this script.
OWNER=HERE.parent
if OWNER.name!='sef-threshold-development':
    ROOT=HERE.parents[2]
else:
    ROOT=OWNER.parents[2]
SYSTEM='Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'
RUNS={'dense':'modernbert-base-v4-recall-seed42-weight1-b16a8','random':'modernbert-base-v4-random-negatives-recall-seed42-weight1-b16a8'}
THRESHOLDS={'dense':[0,.003,.009,.03],'random':[0,.2,.569,.85]}


def shaobj(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp')
    t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)


def prepare():
    runtime=OWNER/'inputs/runtime.json'
    if runtime.exists():return json.loads(runtime.read_text())
    groups_path=ROOT/'SEF/dataset/versions/v4/splits/validation_queries.jsonl'
    groups=[json.loads(l) for l in groups_path.read_text().splitlines() if l.strip()]
    # Predeclare a fixed development ordering without examining answers or scores.
    selected=[]
    for ds,n in [('hotpotqa',34),('two_wiki',33),('musique',33)]:
        rows=sorted([r for r in groups if r['dataset']==ds],key=lambda r:hashlib.sha256(('threshold-dev:'+r['question_id']).encode()).hexdigest())[:n]
        selected.extend(rows)
    # Round robin ensures first 10 covers all three datasets.
    buckets={ds:[r for r in selected if r['dataset']==ds] for ds in ('hotpotqa','two_wiki','musique')}
    selected=[]
    for i in range(34):
        for ds in buckets:
            if i<len(buckets[ds]):selected.append(buckets[ds][i])
    keys={(r['dataset'],r['question_id']) for r in selected};data={}
    for family,name in RUNS.items():
        root=ROOT/'SEF/outputs/modernbert_base_weight1'/family/name
        manifest=json.loads((root/'run_manifest.json').read_text())
        rows=[json.loads(l) for l in (Path(manifest['config']['training']['dataset_root'])/'validation.jsonl').read_text().splitlines() if l.strip()]
        with np.load(root/'validation-probabilities-step-1742.npz') as stored:
            if not np.array_equal(stored['labels'],[r['label'] for r in rows]):raise ValueError('Stored probability order mismatch')
            probs=stored['probabilities']
        byq={key:[] for key in keys}
        for r,p in zip(rows,probs):
            key=(r['dataset'],r['question_id'])
            if key in keys:byq[key].append({'id':r['pair_id'],'text':r['context'],'score':float(p)})
        for key in byq:byq[key].sort(key=lambda r:hashlib.sha256(r['id'].encode()).hexdigest())
        data[family]=byq
    inputs=[];answers={}
    for g in selected:
        key=(g['dataset'],g['question_id']);qid=g['dataset']+'-'+g['question_id']
        inputs.append({'id':qid,'dataset':g['dataset'],'question':g['question'],
                       'candidates':{f:data[f][key] for f in RUNS}})
        answers[qid]=g['answer_aliases']
    atomic(OWNER/'inputs/answers-offline-only.json',answers)
    atomic(runtime,inputs)
    return inputs


def main():
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int,choices=(1,10,100),required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
    if OWNER.name!='sef-threshold-development':raise ValueError('Execute only local owning-workspace copy')
    items=prepare()[:a.limit]
    contract={'runtime_sha256':hashlib.sha256((OWNER/'inputs/runtime.json').read_bytes()).hexdigest(),
              'thresholds':THRESHOLDS,'system_prompt':SYSTEM,'model':'Qwen3.5-9B-AWQ-4bit','temperature':0,'max_tokens':2000,
              'thinking':False,'stage_limit':a.limit,'scope':'development curated validation pairs, not retrieved test candidates',
              'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    atomic(OWNER/'results'/f'plan-{a.limit}.json',contract)
    if not a.execute:print(json.dumps({'questions':a.limit,'qa_calls_max':a.limit*8,'no_dcd':True}));return
    r=requests.get('http://127.0.0.1:9999/v1/models',timeout=10);r.raise_for_status()
    if contract['model'] not in [x['id'] for x in r.json()['data']]:raise ValueError('QA model mismatch')
    for family in RUNS:
        for tau in THRESHOLDS[family]:
            out=OWNER/'results'/family/f'tau-{tau:.3f}'
            fp=shaobj({k:v for k,v in contract.items() if k!='stage_limit'})
            def one(item):
                target=out/'items'/f'{item["id"]}.json'
                if target.exists():
                    old=json.loads(target.read_text())
                    if old['status']=='success' and old['fingerprint']==fp:return
                    raise ValueError('Incompatible success artifact')
                candidates=item['candidates'][family];kept=[c for c in candidates if c['score']>=tau]
                fallback=not kept
                if not kept:kept=[max(candidates,key=lambda c:c['score'])]
                prompt=''.join(f'Wikipedia Title: {c["text"]}\n\n' for c in kept)+f'Question: {item["question"]}\nAnswer: '
                payload={'model':contract['model'],'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':prompt}],
                         'temperature':0,'max_tokens':2000,'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}}
                start=time.perf_counter();attempt=out/'attempts'/f'{item["id"]}.json'
                atomic(attempt,{'state':'started','payload_sha256':shaobj(payload)})
                r=requests.post('http://127.0.0.1:9999/v1/chat/completions',json=payload,timeout=180);r.raise_for_status();body=r.json()
                atomic(attempt,{'state':'responded','payload_sha256':shaobj(payload),'response':body})
                choice=body['choices'][0];meta={**body.get('usage',{}),'finish_reason':choice['finish_reason']}
                answer,protocol=extract_final_answer(choice['message']['content'],meta)
                atomic(target,{'status':'success','fingerprint':fp,'query_id':item['id'],'dataset':item['dataset'],
                    'answer':answer,'raw_response':body,'answer_protocol':protocol,'threshold':tau,'family':family,
                    'pre_count':len(candidates),'post_count':len(kept),'fallback':fallback,'seconds':time.perf_counter()-start,
                    'runtime_gold_access':'none'})
            with ThreadPoolExecutor(max_workers=5) as pool:
                # Bounded batches, no more than five live QA requests.
                for i in range(0,len(items),5):list(pool.map(one,items[i:i+5]))
            atomic(out/f'closed-{a.limit}.json',{'n':a.limit,'status':'closed'})
    # Gold/answers only after generation of every registered condition closes.
    from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
    gold=json.loads((OWNER/'inputs/answers-offline-only.json').read_text());summary=[]
    for family in RUNS:
        for tau in THRESHOLDS[family]:
            out=OWNER/'results'/family/f'tau-{tau:.3f}'
            rows=[json.loads((out/'items'/f'{x["id"]}.json').read_text()) for x in items]
            answers=[gold[x['id']] for x in items];pred=[r['answer'] for r in rows]
            em=QAExactMatch().calculate_metric_scores(answers,pred)[1];f1=QAF1Score().calculate_metric_scores(answers,pred)[1]
            record={'family':family,'threshold':tau,'n':len(rows),'em':float(np.mean([r['ExactMatch'] for r in em])),
                'f1':float(np.mean([r['F1'] for r in f1])),'context_delete_rate':1-sum(r['post_count'] for r in rows)/sum(r['pre_count'] for r in rows),
                'mean_context':float(np.mean([r['post_count'] for r in rows])),
                'prompt_tokens':sum(r['raw_response']['usage']['prompt_tokens'] for r in rows),'qa_calls':len(rows),
                'requested':len(items),'completed':len(rows),'failed':0,'duplicates':0,
                'retrieval_metrics':'N/A: curated pair pools, not a retrieval experiment','scope':contract['scope']}
            summary.append(record)
    atomic(OWNER/'results'/f'summary-{a.limit}.json',{'conditions':summary,'no_threshold_promoted':True})
    reg=ROOT/'docs/rag-experiment-metrics-register.md'
    with reg.open('a') as f:
        f.write(f'\n- {datetime.now(timezone.utc).isoformat()} SEF threshold development smoke-{a.limit}: {a.limit} questions x8 conditions; summary {(OWNER/"results"/f"summary-{a.limit}.json").resolve()}; curated validation candidates, not final test or DCD; no threshold promoted.\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
