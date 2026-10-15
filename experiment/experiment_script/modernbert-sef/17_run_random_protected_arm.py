#!/usr/bin/env python3
"""Single full SEF replacement or dynamic-count arm, frozen candidates only.
No retrieval/DCD parameter runs. Services own all models; client reads text only.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

import pyarrow.parquet as pq
import requests
import yaml
from qa_answer_protocol import extract_final_answer
from sensitivity_format_recovery import recovery_payload, parse_recovery
from runner_support import resolve_paths, index_fingerprint
from sef_selection import policy_from_config, protected_keys, select_with_protection

ROOT = next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
SOURCE = ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full'
SENSITIVITY = ROOT/'experiment/experiment_results/sef-test-sensitivity-01'
ARMS = ('dcd-random-sef',)
SYSTEM = 'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'


def digest(x): return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp')
    t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def load(p): return json.loads(p.read_text())
def choose(scores,tau):
    keys=[s['key'] for s in scores if s['probability']>=tau]
    return keys or [max(scores,key=lambda s:s['probability'])['key']], not keys


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True)
    p.add_argument('--arm',choices=ARMS,required=True);p.add_argument('--run-id',default='sef-random-protected-full-01')
    p.add_argument('--workers',type=int,default=5);p.add_argument('--execute',action='store_true')
    p.add_argument('--family',choices=('dense','random'));p.add_argument('--tau',type=float);a=p.parse_args()
    boundary=a.arm=='native-boundary'
    if boundary and (a.family is None or a.tau is None or not 0<=a.tau<=1):raise ValueError('Boundary family/tau required')
    if a.workers<1 or not all(c.isalnum() or c in '-_' for c in a.run_id):raise ValueError('Invalid parameters')
    owner=ROOT/'experiment/experiment_results'/a.run_id
    if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Execute only owned local copy')
    family=a.family if boundary else ('random' if a.arm=='dcd-random-sef' else 'dense');is_filter=a.arm.endswith('-sef') or boundary
    config=yaml.safe_load((owner/'configs/selected_sef_models.yaml').read_text())
    policy=policy_from_config(config)
    models=config['models'];spec=dict(models[family])
    if policy!={'native_keep_top_k':5,'dense_keep_top_k':5}:raise ValueError('This registered comparison requires 5+5 protection')
    if boundary:spec['threshold']=a.tau
    if models['dense']['threshold']!=.009 or models['random']['threshold']!=.2:raise ValueError('Formal thresholds changed')
    source=SOURCE/('native20' if a.arm.startswith('native') else 'dcd-all')/a.dataset
    cp=load(source/'run-contract.json');paths=resolve_paths(a.dataset)
    if cp['index_fingerprint']!=index_fingerprint(paths):raise ValueError('Index mismatch')
    canonical=[json.loads(l) for l in paths['queries'].read_text().splitlines() if l.strip()]
    if len(canonical)!=1000 or len({r['id'] for r in canonical})!=1000:raise ValueError('Full canonical identity error')
    items=[];dependency=[]
    for c in canonical:
        row=load(source/'results'/f'{c["id"]}.json');pool=row['merged_passage_keys']
        if row['status']!='completed' or row['question']!=c['question'] or row['query_id']!=c['id'] or row['config']['sef_enabled']:raise ValueError('Source identity mismatch')
        if not pool or len(pool)!=len(set(pool)) or len(pool)>20:raise ValueError('Invalid unique pool')
        if bool(row['config']['dcd_enabled'])!=(not a.arm.startswith('native')):raise ValueError('Wrong candidate family')
        selected=None
        if not is_filter:
            if a.arm=='native-at-xN':
                path=owner/a.dataset/'native-dense-sef/items'/f'{c["id"]}.json'
            else:path=owner/a.dataset/'dcd-dense-sef/items'/f'{c["id"]}.json'
            ref=load(path)
            if ref['status']!='success' or ref['query_id']!=c['id']:raise ValueError('Invalid dynamic count source')
            if a.arm=='native-at-xN' and ref['fingerprint']!=digest(load(owner/a.dataset/'native-dense-sef/contract.json')):raise ValueError('Count-source fingerprint differs')
            if a.arm!='native-at-xN' and ref['fingerprint']!=digest(load(owner/a.dataset/'dcd-dense-sef/contract.json')):raise ValueError('Count-source fingerprint differs')
            count=len(ref['keys'])
            if not 1<=count<=len(pool):raise ValueError('Dynamic count out of bounds')
            selected=pool[:count];dependency.append({'id':c['id'],'count':count,'source_sha256':sha(path)})
        native=pool if a.arm.startswith('native') else row['graph_top10_passage_keys']
        dense=[] if a.arm.startswith('native') else row['dense_rerank_top10_passage_keys']
        protected=protected_keys(pool,native,dense,policy) if is_filter else []
        items.append({'id':c['id'],'question':c['question'],'pool':pool,'selected':selected,'protected':protected})
    needed={k for i in items for k in i['pool']};texts={}
    for shard in (Path(cp['index_root'])/'chunk_embeddings').glob('*.parquet'):
        texts.update({r['hash_id']:r['content'] for r in pq.read_table(shard,columns=['hash_id','content']).to_pylist() if r['hash_id'] in needed})
    if set(texts)!=needed:raise ValueError('Missing passage text')
    gen={'model':'Qwen3.5-9B-AWQ-4bit','temperature':0,'max_tokens':2000,'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}}
    contract={'dataset':a.dataset,'arm':a.arm,'source':str(source),'source_contract_sha256':sha(source/'run-contract.json'),
        'index_fingerprint':cp['index_fingerprint'],'runtime_sha256':sha(paths['queries']),'candidate_sha256':digest(items),
        'text_sha256':digest(texts),'count_dependency_sha256':digest(dependency),'generation':gen,'system_prompt':SYSTEM,
        'checkpoint':spec['checkpoint'] if is_filter else None,'threshold':spec['threshold'] if is_filter else None,
        'weights_sha256':sha(Path(spec['checkpoint'])/'model.safetensors') if is_filter else None,
        'sef_selection':policy if is_filter else None,'selection_helper_sha256':sha(Path(__file__).with_name('sef_selection.py')),
        'score_cache_contract_sha256':sha((SENSITIVITY/a.dataset/'dense/contract.json') if a.arm=='native-dense-sef' else (ROOT/'experiment/experiment_results/sef-followup-full-01'/a.dataset/'dcd-random-sef/contract.json')) if is_filter else None,
        'script_sha256':sha(Path(__file__)),'runtime_gold_access':'none','full_size':1000,'scope':'frozen-candidate SEF and equal-count controls; no retrieval'}
    folder=owner/a.dataset/(f'{family}-tau-{a.tau:.6f}' if boundary else a.arm);old=folder/'contract.json';fp=digest(contract)
    if old.exists() and load(old)!=contract:raise ValueError('Changed contract')
    atomic(old,contract)
    if not a.execute:print(json.dumps({'n':1000,'arm':a.arm,'max_qa_calls':1000,'max_new_score_calls':0,'score_cache_only':True}));return
    response=requests.get('http://127.0.0.1:9999/v1/models',timeout=10);response.raise_for_status()
    if gen['model'] not in [m['id'] for m in response.json()['data']]:raise ValueError('QA model mismatch')
    # Checkpoint/corpus-linked cached probabilities avoid loading a model again.
    def one(item):
        target=folder/'items'/f'{item["id"]}.json'
        if target.exists():
            old=load(target)
            if old['status']=='success' and old['fingerprint']==fp and old['query_id']==item['id']:return
            raise ValueError('Invalid success recovery')
        fallback=False;scores=[]
        if is_filter:
            score_file=folder/'scores'/target.name
            if boundary:
                saved=load(SENSITIVITY/a.dataset/family/'scores'/target.name)
                prior=load(SENSITIVITY/a.dataset/family/'contract.json')
                if saved['status']!='success' or saved['fingerprint']!=digest(prior) or prior['checkpoint']!=spec['checkpoint'] or prior['index_fingerprint']!=cp['index_fingerprint']:raise ValueError('Cached score identity mismatch')
                expected=[k for k in item['pool'] if k not in set(item['protected'])]
                if [s['key'] for s in saved['scores']] not in (item['pool'],expected):raise ValueError('Score/pool order mismatch')
                scores=[s for s in saved['scores'] if s['key'] not in set(item['protected'])]
            elif score_file.exists():
                saved=load(score_file)
                if saved['status']!='success' or saved['fingerprint']!=fp:raise ValueError('Invalid score checkpoint')
                scores=saved['scores']
            else:
                cache=(SENSITIVITY/a.dataset/'dense') if a.arm=='native-dense-sef' else (ROOT/'experiment/experiment_results/sef-followup-full-01'/a.dataset/'dcd-random-sef')
                prior=load(cache/'contract.json');saved=load(cache/'scores'/target.name)
                if saved['status']!='success' or saved['query_id']!=item['id'] or saved['fingerprint']!=digest(prior):raise ValueError('Invalid cached scores')
                if prior['checkpoint']!=spec['checkpoint'] or prior['weights_sha256']!=contract['weights_sha256'] or prior['index_fingerprint']!=contract['index_fingerprint'] or prior['runtime_sha256']!=contract['runtime_sha256']:raise ValueError('Cache model/data mismatch')
                if a.arm=='dcd-dense-sef' and prior['text_sha256']!=contract['text_sha256']:raise ValueError('Cache text mismatch')
                if [s['key'] for s in saved['scores']]!=item['pool']:raise ValueError('Cache candidate order mismatch')
                scores=[s for s in saved['scores'] if s['key'] not in set(item['protected'])]
                atomic(score_file,{'status':'success','fingerprint':fp,'query_id':item['id'],'scores':scores,'reused_from':str(cache/'scores'/target.name)})
            keys,fallback=select_with_protection(item['pool'],item['protected'],scores,spec['threshold'])
        else:keys=item['selected']
        prompt=''.join(f'Wikipedia Title: {texts[k]}\n\n' for k in keys)+f'Question: {item["question"]}\nAnswer: '
        payload={**gen,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':prompt}]};ph=digest(payload)
        reuse=None
        # Read only complete successful payloads; never reuse merely equal answers/counts.
        candidates=list((SENSITIVITY/a.dataset).glob(f'*/tau-*/items/{target.name}'))
        candidates += list((owner/a.dataset).glob(f'*/items/{target.name}'))
        for run in ('sef-protected-comparison-full-01','sef-followup-full-01','unified-qa-full-01','sef-threshold-boundary-01'):
            candidates += list((ROOT/'experiment/experiment_results'/run/a.dataset).glob(f'*/items/{target.name}'))
        for prior in candidates:
            old=load(prior)
            if old.get('status')=='success' and old.get('payload_sha256')==ph:
                if prior.is_relative_to(SENSITIVITY):prior_contract=load(prior.parents[2]/'contract.json');g=prior_contract['generation']
                else:prior_contract=load(prior.parents[1]/'contract.json');g=prior_contract['generation']
                if old.get('query_id')!=item['id'] or old.get('fingerprint')!=digest(prior_contract):raise ValueError('Reuse fingerprint/ID mismatch')
                if {k:v for k,v in g.items() if k!='endpoint'}!=gen or prior_contract['index_fingerprint']!=contract['index_fingerprint']:continue
                reuse=(prior,old);break
        recovery=None
        if reuse:
            prior,old=reuse;body=old['raw_response'];answer=old['answer'];protocol=old['answer_protocol'];calls=0
            inherited=old.get('format_recovery')
            if inherited:recovery=inherited.get('recovery_response',inherited)
        else:
            req=folder/'requests'/target.name
            if req.exists():
                saved=load(req)
                if saved.get('status')!='responded' or saved.get('http_status')!=200 or saved['payload_sha256']!=ph:raise ValueError('Unresolved previous request')
                body=json.loads(saved['raw'])
            else:
                atomic(req,{'status':'started','payload_sha256':ph});r=requests.post('http://127.0.0.1:9999/v1/chat/completions',json=payload,timeout=180)
                atomic(req,{'status':'responded','payload_sha256':ph,'http_status':r.status_code,'raw':r.text});r.raise_for_status();body=r.json()
            choice=body['choices'][0];calls=1
            if choice['finish_reason']=='length':
                new=recovery_payload(payload,body);req=folder/'recovery-requests'/target.name
                if req.exists():
                    saved=load(req)
                    if saved.get('status')!='responded' or saved.get('http_status')!=200 or saved['payload_sha256']!=digest(new):raise ValueError('Unresolved recovery')
                    recovered=json.loads(saved['raw'])
                else:
                    atomic(req,{'status':'started','payload_sha256':digest(new)});r=requests.post('http://127.0.0.1:9999/v1/chat/completions',json=new,timeout=180)
                    atomic(req,{'status':'responded','payload_sha256':digest(new),'http_status':r.status_code,'raw':r.text});r.raise_for_status();recovered=r.json()
                answer=parse_recovery(recovered);protocol='one_structured_format_recovery';recovery=recovered;calls=2
            else:answer,protocol=extract_final_answer(choice['message']['content'],{**body.get('usage',{}),'finish_reason':choice['finish_reason']})
        atomic(target,{'status':'success','fingerprint':fp,'query_id':item['id'],'question':item['question'],
            'answer':answer,'answer_protocol':protocol,'raw_response':body,'format_recovery':recovery,'keys':keys,
            'pool':item['pool'],'protected_keys':item['protected'],'scored_keys':[s['key'] for s in scores],
            'sef_selection':policy if is_filter else None,'sef_scores':scores,'fallback':fallback,'payload_sha256':ph,'qa_calls':calls,
            'reused_from':str(reuse[0]) if reuse else None,'pre_count':len(item['pool']),'post_count':len(keys)})
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i in range(0,1000,a.workers):list(ex.map(one,items[i:i+a.workers]))
    from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
    answers={}
    for line in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.jsonl').read_text().splitlines():
        r=json.loads(line);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
    gold={}
    for line in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.official_gold_evidence.jsonl').read_text().splitlines():
        r=json.loads(line);block=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in block['evidence']}
    rows=[load(folder/'items'/f'{i["id"]}.json') for i in items]
    em=QAExactMatch().calculate_metric_scores([answers[i['id']] for i in items],[r['answer'] for r in rows])[1]
    f1=QAF1Score().calculate_metric_scores([answers[i['id']] for i in items],[r['answer'] for r in rows])[1]
    per=[]
    for item,row,e,f in zip(items,rows,em,f1):
        g=gold[item['id']];keys=row['keys'];metrics={'evidence_recall':len(set(keys)&g)/len(g),'fcr':int(g<=set(keys))}
        for k in (1,2,5):metrics[f'recall_at_{k}']=len(set(keys[:k])&g)/len(g)
        metrics['coverage_at_5']=metrics['recall_at_5'];metrics['full_support_at_5']=int(g<=set(keys[:5]))
        per.append({'id':item['id'],'em':e['ExactMatch'],'f1':f['F1'],**metrics})
    summary={'status':'completed','dataset':a.dataset,'arm':a.arm,'n':1000,
        'em':sum(x['em'] for x in per)/1000,'f1':sum(x['f1'] for x in per)/1000,
        'evidence':{k:sum(x[k] for x in per)/1000 for k in per[0] if k not in ('id','em','f1')},
        'avg_context':sum(r['post_count'] for r in rows)/1000,
        'context_delete_rate':1-sum(r['post_count'] for r in rows)/sum(r['pre_count'] for r in rows),
        'tokens_success':{k:sum(r['raw_response']['usage'].get(k,0)+(r.get('format_recovery') or {}).get('usage',{}).get(k,0) for r in rows) for k in ('prompt_tokens','completion_tokens','total_tokens')},
        'qa_prompt_tokens_per_item_mean':sum((r.get('format_recovery') or r['raw_response'])['usage']['prompt_tokens'] for r in rows)/1000,
        'qa_calls':sum(r['qa_calls'] for r in rows),'reuse':sum(bool(r['reused_from']) for r in rows),
        'qa_request_ledger_calls':len(list((folder/'requests').glob('*.json')))+len(list((folder/'recovery-requests').glob('*.json'))),
        'format_recoveries':sum(bool(r.get('format_recovery')) for r in rows),'fallback':sum(r['fallback'] for r in rows),
        'protocol':{'requested':1000,'completed':1000,'failed':0,'duplicates':0,'runtime_gold_access':'none'},'per_item':per}
    atomic(folder/'summary-1000.json',summary)
    with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as f:f.write(f'\n- {datetime.now(timezone.utc).isoformat()} SEF followup {a.dataset}/{a.arm} full1000/1000; summary `{folder/"summary-1000.json"}`; human_authorized_gate_skip1/10/100; no DCD retrieval, frozen candidate QA.\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='per_item'},indent=2))


if __name__=='__main__':main()
