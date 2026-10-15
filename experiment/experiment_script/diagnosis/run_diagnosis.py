#!/usr/bin/env python3
"""D01 frozen-candidate diagnostic replay; no index/model loading or runtime Gold."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import threading
import time
import requests
import pyarrow.parquet as pq
from qa_answer_protocol import extract_final_answer
from sensitivity_format_recovery import recovery_payload, parse_recovery

ROOT = next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER = ROOT/'experiment/experiment_results/diagnosis/D01'
RESULTS = ROOT/'experiment/experiment_results'
SOURCE = RESULTS/'dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full'
ARMS = ('dcf','protected-only','native-matched','pool-rerank-matched','interleave','unified-rerank','entity-link-order')
GEN = {'model':'Qwen3.5-9B-AWQ-4bit','temperature':0,'max_tokens':2000,'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}}
SYSTEM = 'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'
QA = 'http://127.0.0.1:9999/v1'
RR = 'http://127.0.0.1:12002/v1'
RR_MODEL = 'bge-reranker-v2-m3'


def load(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def now(): return datetime.now(timezone.utc).isoformat()
def prompt(question,keys,texts):
    return {**GEN,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':''.join(f'Wikipedia Title: {texts[k]}\n\n' for k in keys)+f'Question: {question}\nAnswer: '}]}
def words(s): return set(re.findall(r'[a-z0-9]+',s.casefold()))-{'the','of','and','a','an','in','on','at','to','is','was','for','by','with'}
def linked_order(question,keys,texts):
    remaining=list(keys);out=[];front=words(question)
    titles={k:words(texts[k].split('\n',1)[0]) for k in keys}
    while remaining:
        k=max(remaining,key=lambda k:(len(titles[k]&front),len(words(texts[k])&front),-keys.index(k)))
        out.append(k);remaining.remove(k);front=front|titles[k]
    return out

def interleave(keys,native,dense):
    selected=set(keys);out=[]
    for i in range(max(len(native),len(dense))):
        for branch in (native,dense):
            if i<len(branch) and branch[i] in selected and branch[i] not in out:out.append(branch[i])
    return out+[k for k in keys if k not in out]

def post_saved(path,url,payload):
    ph=digest(payload)
    if path.exists():
        saved=load(path)
        if saved['payload_sha256']!=ph:raise ValueError('Request identity mismatch')
        if saved['status']!='responded':raise RuntimeError(f'Uncertain prior request; inspect before resending: {path}')
    else:
        atomic(path,{'status':'started','at':now(),'url':url,'payload_sha256':ph,'payload':payload})
        started=time.monotonic()
        r=requests.post(url,json=payload,timeout=240,allow_redirects=False)
        saved={'status':'responded','at':now(),'url':url,'payload_sha256':ph,'payload':payload,'http_status':r.status_code,'raw':r.text,'wall_seconds':time.monotonic()-started}
        atomic(path,saved)
    if saved['http_status']!=200:raise RuntimeError(f'HTTP {saved["http_status"]}: {path}')
    return json.loads(saved['raw']),saved


def rerank(folder,qid,question,keys,texts):
    payload={'model':RR_MODEL,'query':question,'documents':[texts[k] for k in keys],'top_n':len(keys)}
    body,req=post_saved(folder/f'{qid}.json',RR+'/rerank',payload)
    raw=body.get('results')
    if not isinstance(raw,list):raise ValueError('Reranker must return results')
    indices=[r['index'] for r in raw]
    if len(indices)!=len(keys) or any(type(i)is not int for i in indices) or set(indices)!=set(range(len(keys))):raise ValueError('Incomplete rerank permutation; no fallback')
    return [keys[i] for i in indices]


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True)
    ap.add_argument('--limit',type=int,choices=(1,10,100,1000),required=True);ap.add_argument('--workers',type=int,default=5)
    ap.add_argument('--preflight-only',action='store_true');ap.add_argument('--full-authorization',type=Path)
    a=ap.parse_args()
    if Path(__file__).resolve().parent not in (OWNER/'scripts',OWNER/'full-scripts'):raise ValueError('Execute the frozen owned copy only')
    if a.workers<1:raise ValueError('Invalid workers')
    authorization=None
    if a.limit==1000:
        if not a.full_authorization:raise ValueError('Full requires explicit authorization')
        authorization=load(a.full_authorization)
        if not (authorization.get('approved') is True and authorization.get('include_known_regressions') is True
                and authorization.get('candidate')=='D01' and authorization.get('limit')==1000
                and a.dataset in authorization.get('datasets',[]) and authorization.get('arms')==list(ARMS)
                and authorization.get('generation')==GEN and authorization.get('qa_endpoint')==QA
                and authorization.get('reranker_endpoint')==RR and authorization.get('reranker_model')==RR_MODEL):
            raise ValueError('Authorization scope mismatch')
    folder=OWNER/a.dataset
    runtime=ROOT/'experiment/shared/01_corpora'/a.dataset/'runtime.jsonl'
    canonical=[{'id':r['id'],'question':r['question']} for r in (json.loads(l) for l in runtime.read_text().splitlines() if l.strip())]
    assert len(canonical)==1000 and len({r['id'] for r in canonical})==1000
    assert all(re.fullmatch(r'[A-Za-z0-9_-]+',r['id']) for r in canonical)
    refroot=RESULTS/'sef-protected-comparison-full-01'/a.dataset/'dcd-dense-sef'
    natroot=RESULTS/'unified-qa-full-01'/a.dataset/'native-top20'
    refcontract=load(refroot/'contract.json');natcontract=load(natroot/'contract.json')
    assert refcontract['generation']==natcontract['generation']==GEN
    assert refcontract['system_prompt']==natcontract['system_prompt']==SYSTEM
    assert refcontract['index_fingerprint']==natcontract['index_fingerprint']
    assert refcontract['runtime_sha256']==natcontract['runtime_sha256']==sha(runtime)
    # Verify frozen index identities without opening vectors/graphs in a RAG instance.
    seal=ROOT/'experiment/shared/02_indexs'/a.dataset/'SEALED.json'
    assert sha(seal)==refcontract['index_fingerprint']['sealed_index_sha256']
    corpus=runtime.with_name('corpus.jsonl');texts={}
    indexroot=Path(load(SOURCE/'dcd-all'/a.dataset/'run-contract.json')['index_root'])
    for shard in (indexroot/'chunk_embeddings').glob('*.parquet'):
        for r in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
            texts[r['hash_id']]=r['content']
    if not texts:raise ValueError('No frozen index passage text')
    selected=[];snapshot=[]
    for c in canonical:
        r=load(refroot/'items'/f'{c["id"]}.json');n=load(natroot/'items'/f'{c["id"]}.json')
        s=load(SOURCE/'dcd-all'/a.dataset/'results'/f'{c["id"]}.json')
        assert r['status']==n['status']=='success' and s['status']=='completed'
        assert r['query_id']==n['query_id']==s['query_id']==c['id'] and r['question']==n['question']==s['question']==c['question']
        assert r['fingerprint']==digest(refcontract) and n['fingerprint']==digest(natcontract)
        keys=r['keys'];pool=r['pool'];protected=r['protected_keys']
        assert pool==s['merged_passage_keys'] and set(protected)<=set(keys)<=set(pool) and len(keys)==len(set(keys))
        assert all(k in texts for k in pool+n['pool'])
        assert r['payload_sha256']==digest(prompt(c['question'],keys,texts))
        assert n['payload_sha256']==digest(prompt(c['question'],n['keys'],texts))
        assert len(n['pool'])==20 and 1<=len(keys)<=20
        entry={**c,'keys':keys,'pool':pool,'protected':protected,'native20':n['pool'],'native':s['graph_top10_passage_keys'],'dense':s['dense_rerank_top10_passage_keys']}
        selected.append(entry)
        snapshot.append({'id':c['id'],'ref_sha':sha(refroot/'items'/f'{c["id"]}.json'),'native_sha':sha(natroot/'items'/f'{c["id"]}.json'),'candidate_sha':sha(SOURCE/'dcd-all'/a.dataset/'results'/f'{c["id"]}.json')})
    needed={k for c in selected for k in c['pool']}
    native_needed={k for c in selected for k in c['native20']}
    assert digest({k:texts[k] for k in needed})==refcontract['text_sha256']
    assert digest({k:texts[k] for k in native_needed})==natcontract['text_sha256']
    contract={'candidate':'D01','dataset':a.dataset,'generation':GEN,'system':SYSTEM,'qa_endpoint':QA,'reranker_endpoint':RR,'reranker_model':RR_MODEL,
        'source_sha256':{p.name:sha(p) for p in Path(__file__).parent.glob('*.py')},'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'runtime_sha256':sha(runtime),'ordered_ids_sha256':digest([c['id'] for c in canonical]),'corpus_sha256':sha(corpus),'index_fingerprint':refcontract['index_fingerprint'],
        'ref_contract_sha256':sha(refroot/'contract.json'),'native_contract_sha256':sha(natroot/'contract.json'),'snapshots_sha256':digest(snapshot),'runtime_gold_access':'none',
        'index_instances':0,'context_source':'one_dataset_corpus_text_only; frozen candidates','arms':list(ARMS),'budget_match':'per-question passage count, NOT token count'}
    cp=folder/'contract.json'
    execution_contract=contract
    if cp.exists() and load(cp)!=contract:
        prior=load(cp)
        # Source-only full orchestration extension: preserve exact validated semantics.
        ignored={'source_sha256','git_commit'}
        if not authorization or {k:v for k,v in prior.items() if k not in ignored}!={k:v for k,v in contract.items() if k not in ignored}:
            raise ValueError('Changed result-defining contract; new candidate required')
        for name,value in prior['source_sha256'].items():
            if sha(OWNER/'scripts'/name)!=value:raise ValueError('Original frozen source changed')
        contract=prior
    fp=digest(contract)
    if not cp.exists():atomic(cp,contract)
    if authorization:
        execution={'at':now(),'execution_contract':execution_contract,'reused_result_contract_sha256':fp,
                   'authorization_sha256':sha(a.full_authorization),'human_authorized_gate_skip':authorization['human_authorized_gate_skip']}
        atomic(folder/'full-execution.json',execution)
    services={}
    for name,url,model in (('qa',QA,GEN['model']),('reranker',RR,RR_MODEL)):
        rr=requests.get(url+'/models',timeout=10,allow_redirects=False);rr.raise_for_status();body=rr.json()
        if model not in [m['id'] for m in body['data']]:raise ValueError(f'{name} model identity mismatch')
        services[name]=body
    atomic(folder/f'preflight-{a.limit}.json',{'at':now(),'services':services,'workers':a.workers,'memory':subprocess.check_output(['free','-h'],text=True),'contract_sha256':fp,'max_primary_qa':6*a.limit,'max_format_recovery':6*a.limit,'max_rerank':2*a.limit,'new_sef_calls':0,'index_instances':0})
    if a.preflight_only:print('PREFLIGHT PASSED',a.dataset,fp,flush=True);return
    if a.limit>1 and not (folder/'summary-1.json').exists():raise ValueError('Missing smoke1')
    if a.limit>10 and not (folder/'summary-10.json').exists():raise ValueError('Missing smoke10')
    active=list(ARMS)
    if a.limit>=100 and not authorization:
        previous=load(folder/'summary-10.json')
        active=[arm for arm in ARMS if previous['arms'][arm]['gate_decision']=='passed']
    start=time.monotonic();lock=threading.Lock();running=0;peak=0
    def valid(p,qid):
        if not p.exists():return False
        try:
            x=load(p);return x.get('status')=='success' and x.get('query_id')==qid and x.get('fingerprint')==fp
        except (ValueError,OSError):return False
    def one(c):
        nonlocal running,peak
        with lock:running+=1;peak=max(peak,running)
        try:
            qid=c['id'];keys=c['keys'];plans={
                'dcf':keys,'protected-only':[k for k in c['pool'] if k in set(c['protected'])],
                'native-matched':c['native20'][:len(keys)],'interleave':interleave(keys,c['native'],c['dense']),
                'entity-link-order':linked_order(c['question'],keys,texts)}
            if 'pool-rerank-matched' in active and not valid(folder/'pool-rerank-matched/items'/f'{qid}.json',qid):
                plans['pool-rerank-matched']=rerank(folder/'rerank-pool',qid,c['question'],c['pool'],texts)[:len(keys)]
            if 'unified-rerank' in active and not valid(folder/'unified-rerank/items'/f'{qid}.json',qid):
                plans['unified-rerank']=rerank(folder/'rerank-selected',qid,c['question'],keys,texts)
            for arm in active:
                target=folder/arm/'items'/f'{qid}.json'
                if valid(target,qid):continue
                chosen=plans[arm];assert chosen and len(chosen)==len(set(chosen))
                if arm in ('interleave','unified-rerank','entity-link-order'):assert set(chosen)==set(keys)
                if arm in ('native-matched','pool-rerank-matched'):assert len(chosen)==len(keys)
                payload=prompt(c['question'],chosen,texts);ph=digest(payload)
                reused=None
                candidates=[refroot/'items'/f'{qid}.json',natroot/'items'/f'{qid}.json']
                candidates.extend(folder.glob(f'*/items/{qid}.json'))
                for p in candidates:
                    old=load(p)
                    if p.is_relative_to(folder):good=old.get('fingerprint')==fp
                    else:good=old.get('fingerprint')==digest(refcontract if p.is_relative_to(refroot) else natcontract)
                    if good and old.get('status')=='success' and old.get('query_id')==qid and old.get('payload_sha256')==ph:
                        reused=(p,old);break
                call_count=0;recovery=None;started=time.monotonic()
                if reused:
                    p,old=reused;answer=old['answer'];protocol=old['answer_protocol'];body=old['raw_response'];recovery=old.get('format_recovery')
                else:
                    if arm=='dcf':raise RuntimeError('Reference payload did not match; do not rerun baseline')
                    body,_=post_saved(folder/arm/'requests'/f'{qid}.json',QA+'/chat/completions',payload);call_count=1
                    choice=body['choices'][0]
                    if choice['finish_reason']=='length':
                        rp=recovery_payload(payload,body);recovery,_=post_saved(folder/arm/'recovery-requests'/f'{qid}.json',QA+'/chat/completions',rp)
                        answer=parse_recovery(recovery);protocol='one_structured_format_recovery';call_count=2
                    else:answer,protocol=extract_final_answer(choice['message']['content'],{'finish_reason':choice['finish_reason'],**body.get('usage',{})})
                atomic(target,{'status':'success','fingerprint':fp,'query_id':qid,'question':c['question'],'arm':arm,'keys':chosen,'reference_keys':keys,
                    'pool':c['pool'],'answer':answer,'answer_protocol':protocol,'payload_sha256':ph,'raw_response':body,'format_recovery':recovery,
                    'qa_calls_new':call_count,'reused_from':str(reused[0]) if reused else None,'context_characters':sum(len(texts[k]) for k in chosen),
                    'wall_seconds':time.monotonic()-started,'runtime_gold_access':'none'})
            print('completed',a.dataset,qid,flush=True)
        finally:
            with lock:running-=1
    try:
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for offset in range(0,a.limit,a.workers):list(ex.map(one,selected[offset:min(a.limit,offset+a.workers)]))
    except Exception as e:
        atomic(folder/f'failed-{a.limit}.json',{'at':now(),'error':repr(e),'status':'protocol_failure'});raise
    # Gold is opened only after every active arm's generation is complete.
    from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
    answers={}
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.jsonl').read_text().splitlines():
        r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
    gold={}
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.official_gold_evidence.jsonl').read_text().splitlines():
        r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
    summaries={};allrows={};ids=[c['id'] for c in canonical[:a.limit]]
    for arm in active:
        rows=[load(folder/arm/'items'/f'{i}.json') for i in ids];allrows[arm]=rows
        assert all(valid(folder/arm/'items'/f'{i}.json',i) for i in ids)
        em=QAExactMatch().calculate_metric_scores([answers[i] for i in ids],[r['answer'] for r in rows])[1]
        f1=QAF1Score().calculate_metric_scores([answers[i] for i in ids],[r['answer'] for r in rows])[1]
        per=[]
        for i,r,e,f in zip(ids,rows,em,f1):
            g=gold[i];k=r['keys'];metrics={'id':i,'em':e['ExactMatch'],'f1':f['F1'],'evidence_recall':len(g&set(k))/len(g),'fcr':int(g<=set(k))}
            for n in (1,2,5):metrics[f'recall_at_{n}']=len(g&set(k[:n]))/len(g)
            metrics['coverage_at_5']=metrics['recall_at_5'];metrics['full_support_at_5']=int(g<=set(k[:5]));per.append(metrics)
        s={k:sum(r[k] for r in per)/a.limit for k in per[0] if k!='id'}
        usages=[r.get('format_recovery') or r['raw_response'] for r in rows]
        s.update({'n':a.limit,'avg_k':sum(len(r['keys']) for r in rows)/a.limit,'avg_context_characters':sum(r['context_characters'] for r in rows)/a.limit,
            'avg_final_prompt_tokens':sum(r['usage']['prompt_tokens'] for r in usages)/a.limit,'qa_calls_new':sum(r['qa_calls_new'] for r in rows),
            'reused_items':sum(bool(r['reused_from']) for r in rows),'format_recoveries':sum(bool(r['format_recovery']) for r in rows),
            'effective_token_usage':{k:sum(r['raw_response']['usage'].get(k,0)+(r.get('format_recovery') or {}).get('usage',{}).get(k,0) for r in rows) for k in ('prompt_tokens','completion_tokens','total_tokens')},
            'per_item':per,'gate_decision':'passed'})
        summaries[arm]=s
    baseline=summaries['dcf'];baseby={r['id']:r for r in baseline['per_item']}
    audit=[]
    for arm,s in summaries.items():
        s['delta_em_pp']=100*(s['em']-baseline['em']);s['delta_f1_pp']=100*(s['f1']-baseline['f1'])
        if a.limit>=10 and (s['delta_f1_pp'] < -2.00000001 or s['delta_em_pp'] < -5.00000001):s['gate_decision']='hold_quality_regression'
        if arm in ('interleave','unified-rerank','entity-link-order'):
            assert s['fcr']==baseline['fcr'] and s['evidence_recall']==baseline['evidence_recall']
        for r,m,b in zip(allrows[arm],s['per_item'],allrows['dcf']):
            bm=baseby[r['query_id']]
            if r['answer']!=b['answer'] or r['keys']!=b['keys']:
                audit.append({'arm':arm,'id':r['query_id'],'question':r['question'],'answer_before':b['answer'],'answer_after':r['answer'],
                    'keys_before':b['keys'],'keys_after':r['keys'],'context_before':[texts[k] for k in b['keys']],'context_after':[texts[k] for k in r['keys']],
                    'metrics_before':bm,'metrics_after':m,'delta_f1':m['f1']-bm['f1'],'cause_status':'diagnostic mechanism limitation or generation variation; no automatic gold tuning'})
    summary={'at':now(),'candidate':'D01','dataset':a.dataset,'stage':f'smoke-{a.limit}' if a.limit!=1000 else 'full','requested':a.limit,'completed':a.limit,
        'failed':0,'duplicates':0,'runtime_gold_access':'none','contract_sha256':fp,'configured_workers':a.workers,'peak_concurrent_query_workers':peak,
        'wall_seconds_this_invocation':time.monotonic()-start,'cost_scope':'frozen-candidate QA replay; NOT end-to-end',
        'actual_cumulative_qa_request_files':sum(len(list((folder/arm/sub).glob('*.json'))) for arm in ARMS for sub in ('requests','recovery-requests')),
        'actual_cumulative_rerank_request_files':sum(len(list((folder/sub).glob('*.json'))) for sub in ('rerank-pool','rerank-selected')),
        'arms':summaries,'inactive_arms':[arm for arm in ARMS if arm not in active],'selection':'hold_diagnostic_only'}
    dest=folder/f'summary-{a.limit}.json';atomic(dest,summary);atomic(folder/f'paired-audit-{a.limit}.json',audit)
    atomic(folder/f'closed-{a.limit}.json',{'status':'closed','ordered_ids':ids,'summary_sha256':sha(dest)})
    register=ROOT/'docs/rag-experiment-metrics-register.md'
    with register.open('a') as f:f.write(f'\n- {now()} D01 diagnosis {a.dataset} {summary["stage"]} {a.limit}/{a.limit}; EM/F1/Recall1,2,5/coverage5/full5/ER/FCR/K/tokens/calls/protocol in `{dest}`; contract {fp}; selection hold; offline gold only; QA replay.\n')
    print(json.dumps({arm:{k:v for k,v in s.items() if k not in ('per_item','effective_token_usage')} for arm,s in summaries.items()},ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':main()
