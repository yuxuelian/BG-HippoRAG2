#!/usr/bin/env python3
"""True online paired rescue0/rescue3, one sealed index per dataset process."""
import argparse,hashlib,json,subprocess,threading,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime,timezone
import requests
from runner_support import resolve_paths,index_fingerprint,parse_sealed_index_config,load_runtime_items
from hipporag import HippoRAG
from hipporag.utils.config_utils import BaseConfig
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.dsrr import DSRR,RescueSettings,Passage,object_schema
from hipporag.qa_rescue_adapter import HippoRescueAdapter
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
MODEL='Qwen3.5-9B-AWQ-4bit'
CHECKPOINT=ROOT/'SEF/outputs/modernbert_base_weight1/dense/modernbert-base-v4-recall-seed42-weight1-b16a8/checkpoint-step-00001742'
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def now():return datetime.now(timezone.utc).isoformat()
def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True);p.add_argument('--limit',type=int,choices=(1,10,100),required=True);p.add_argument('--workers',type=int,default=5);a=p.parse_args()
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/DSRR02-r1':raise ValueError('Owned scripts only')
    paths=resolve_paths(a.dataset);folder=OWNER/a.dataset;items=load_runtime_items(paths['queries'],a.limit)
    cfg=parse_sealed_index_config(paths,a.dataset,folder/'index-llm-cache')
    cfg.qa_top_k=15;cfg.qa_dense_top_k=5;cfg.qa_dense_candidate_top_k=30
    cfg.reranker_base_url='http://127.0.0.1:12002/v1';cfg.reranker_model_name='bge-reranker-v2-m3'
    cfg.sef_enabled=True;cfg.sef_endpoint='http://127.0.0.1:12003';cfg.sef_checkpoint=str(CHECKPOINT)
    cfg.qa_tokenizer_url='http://127.0.0.1:12030/tokenize'
    priorroot=ROOT/'experiment/experiment_results/diagnosis/DP02'/a.dataset
    if not (priorroot/f'summary-{a.limit}.json').exists():raise ValueError('Prior complete same-size DP02 stage unavailable')
    priorcp=load(priorroot/'contract.json')
    if priorcp['index_fingerprint']!=index_fingerprint(paths):raise ValueError('Old snapshot index mismatch')
    cp={'candidate':'DSRR02-r1','dataset':a.dataset,'index_fingerprint':index_fingerprint(paths),'runtime_sha256':sha(paths['queries']),
        'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [*Path(__file__).parent.glob('*.py'),ROOT/'src/hipporag/qa_rescue.py',ROOT/'src/hipporag/dsrr.py',ROOT/'src/hipporag/qa_rescue_adapter.py',ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/passage_rerank.py']},
        'initial_native':15,'initial_dense':5,'raw_dense':30,'native_keep':5,'dense_filter':False,'sef_checkpoint':str(CHECKPOINT),'weights_sha256':sha(CHECKPOINT/'model.safetensors'),
        'threshold':.009,'qa_model':MODEL,'qa_endpoint':'http://127.0.0.1:9999/v1','tokenizer':cfg.qa_tokenizer_url,'settings':vars(RescueSettings()),'arms':['off','dsrr'],'planner_source':'DP02 cached DeepSeek; zero new external calls','prior_contract_sha256':sha(priorroot/'contract.json'),'runtime_gold_access':'none'}
    fp=digest(cp)
    if (folder/'contract.json').exists() and load(folder/'contract.json')!=cp:raise ValueError('Contract changed')
    if not (folder/'contract.json').exists():atomic(folder/'contract.json',cp)
    if a.limit>1 and not (folder/'summary-1.json').exists():raise ValueError('Missing smoke1')
    if a.limit==100 and load(folder/'summary-10.json')['decision']!='passed':raise ValueError('Failed smoke10')
    statuses={}
    for url,model in [('http://127.0.0.1:9999/v1/models',MODEL),('http://127.0.0.1:12001/v1/models','bge-m3'),('http://127.0.0.1:12002/v1/models','bge-reranker-v2-m3')]:
        r=requests.get(url,timeout=10,allow_redirects=False);r.raise_for_status();statuses[url]=r.json();assert model in [m['id'] for m in r.json()['data']]
    statuses['sef']='DP02 exact initial selection reused; no new SEF calls'
    reuse_root=ROOT/'experiment/experiment_results/diagnosis/DSRR02'/a.dataset
    oldcp=load(reuse_root/'contract.json')
    excluded={'source_commit','source_sha256','candidate'}
    if {k:v for k,v in oldcp.items() if k not in excluded}!={k:v for k,v in cp.items() if k not in excluded}:raise ValueError('Old comparison semantics mismatch')
    oldsource=subprocess.check_output(['git','show',oldcp['source_commit']+':src/hipporag/dsrr.py'],cwd=ROOT,text=True)
    oldhash=oldcp['source_sha256']['src/hipporag/dsrr.py']
    if __import__('hashlib').sha256(oldsource.encode()).hexdigest()!=oldhash:raise ValueError('Old source commit mismatch')
    current=(ROOT/'src/hipporag/dsrr.py').read_text()
    patch_block="""                if obj['answer'] is not None:
                    # answerable=false is authoritative. Preserve the raw response
                    # in response events; never turn stray answer text into success.
                    event('contradictory_abstention', component=component,
                          discarded_answer=obj['answer'], evidence_ids=ids,
                          failure_type=obj['failure_type'])
                    obj['answer'] = None"""
    if current.replace(patch_block,"                if obj['answer'] is not None: raise ProtocolError('Malformed abstention answer')")!=oldsource:raise ValueError('Unreviewed algorithm changes')
    atomic(folder/f'preflight-{a.limit}.json',{'at':now(),'services':statuses,'memory':subprocess.check_output(['free','-h'],text=True),'workers':a.workers,'gold_runtime':'none','index_instances':1})
    start=time.monotonic();lock=threading.Lock();active=0;peak=0
    runtime_cfg=BaseConfig(llm_name=MODEL,llm_base_url='http://127.0.0.1:9999/v1',max_new_tokens=1000,temperature=0,max_retry_attempts=0,
        llm_extra_body={'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}},llm_cache_dir=str(folder/'qa-llm-cache'))
    runtime_llm=CacheOpenAI.from_experiment_config(runtime_cfg)
    try:
      with HippoRAG(global_config=cfg) as rag:
        rag.qa_llm=runtime_llm;rag.extraction_llm=runtime_llm
        if rag.rerank_filter is not None:rag.rerank_filter.llm_infer_fn=runtime_llm.infer
        if not rag.ready_to_retrieve:rag.prepare_retrieval_objects()
        # Producer identity was needed only to load the immutable index.
        cfg.llm_name=MODEL
        def one(item):
            nonlocal active,peak
            target=folder/'items'/f'{item["id"]}.json'
            if target.exists():
                x=load(target)
                if x['status']=='success' and x['fingerprint']==fp:return
                raise ValueError('Invalid recovered success')
            with lock:active+=1;peak=max(peak,active)
            adapter=HippoRescueAdapter(rag);qid=item['id'];query=item['question']
            try:
                olditem=reuse_root/'items'/f'{qid}.json'
                if olditem.exists():
                    saved=load(olditem)
                    if saved['status']!='success' or saved['fingerprint']!=digest(oldcp):raise ValueError('Invalid old success')
                    responses=[e for e in saved['arms']['dsrr']['events'] if e['kind']=='response' and e['component'] in ('answer','recheck','fallback')]
                    if any(json.loads(e['raw']).get('answerable')is False and json.loads(e['raw']).get('answer')is not None for e in responses):raise ValueError('Old success affected by patch')
                    atomic(target,{**saved,'fingerprint':fp,'reused_from':str(olditem),'reused_under':'only contradictory abstention normalization changed, no old contradiction'})
                    print('reused success',a.dataset,qid,flush=True);return
                initial_path=folder/'initial'/f'{qid}.json'
                if initial_path.exists():
                    saved=load(initial_path);assert saved['fingerprint']==fp
                    initial=[Passage(**p) for p in saved['passages']];selection=saved['selection']
                else:
                    saved=load(priorroot/'initial'/f'{qid}.json');assert saved['fingerprint']==digest(priorcp)
                    initial=[Passage(**p) for p in saved['passages']];selection=saved['selection']
                    atomic(initial_path,{'fingerprint':fp,'query_id':qid,'passages':[vars(p) for p in initial],'selection':selection,'source_sha256':sha(priorroot/'initial'/f'{qid}.json')})
                # Request-level local cache for exact identical model payloads only.
                def llm(messages,schema,budget):
                    req={'messages':messages,'schema':schema,'budget':budget,'model':MODEL};h=digest(req);path=folder/'generation-requests'/qid/f'{h}.json'
                    if path.exists():
                        x=load(path)
                        if x['status']!='responded' or x['request']!=req:raise ValueError('Uncertain previous request')
                        return x['raw'],{**x['metadata'],'experiment_payload_reuse':True}
                    oldrequest=reuse_root/'generation-requests'/qid/f'{h}.json'
                    if oldrequest.exists():
                        x=load(oldrequest)
                        if x['status']!='responded' or x['request']!=req:raise ValueError('Uncertain old request')
                        atomic(path,{**x,'reused_from':str(oldrequest)})
                        return x['raw'],{**x['metadata'],'experiment_payload_reuse':True}
                    atomic(path,{'status':'started','request':req});raw,meta=adapter.llm(messages,schema,budget)
                    atomic(path,{'status':'responded','request':req,'raw':raw,'metadata':meta});return raw,{**meta,'experiment_payload_reuse':False}
                def retrieve(seed,round_number):
                    h=digest({'seed':seed,'round':round_number});path=folder/'retrieval-requests'/qid/f'{h}.json'
                    if path.exists():
                        x=load(path)
                        if x['status']!='success':raise ValueError('Incomplete prior retrieval')
                        return [Passage(**p) for p in x['passages']]
                    oldrequest=reuse_root/'retrieval-requests'/qid/f'{h}.json'
                    if oldrequest.exists():
                        x=load(oldrequest)
                        if x['status']!='success':raise ValueError('Uncertain old retrieval')
                        atomic(path,{**x,'reused_from':str(oldrequest)})
                        return [Passage(**p) for p in x['passages']]
                    atomic(path,{'status':'started','seed':seed,'round':round_number,'sef_enabled':False})
                    passages=adapter.retrieve(seed,round_number)
                    atomic(path,{'status':'success','seed':seed,'round':round_number,'passages':[vars(p) for p in passages],'sef_enabled':False})
                    return passages
                prior_plan=load(priorroot/'planner-requests'/f'{qid}.json')
                if prior_plan['status']!='responded':raise ValueError('No completed cached plan')
                def planner(messages,schema,budget):
                    if json.loads(messages[1]['content'])!={'question':query}:raise ValueError('Plan query mismatch')
                    return prior_plan['raw'],{**prior_plan['metadata'],'reused_existing_plan':True}
                events=[]
                def emit(e):events.append(e);atomic(folder/'traces/dsrr'/f'{qid}.json',{'fingerprint':fp,'events':events})
                result=DSRR(llm,retrieve,adapter.token_count,RescueSettings(),emit,planner=planner).run(query,initial)
                schema=object_schema({'answerable':{'type':'boolean'},'answer':{'anyOf':[{'type':'string'},{'type':'null'}]},'evidence_ids':{'type':'array','items':{'type':'string','enum':[p.id for p in initial]}}})
                data={'original_question':query,'current_question':query,'completed_qa':[],'context_all':[{'passage_id':p.id,'text':p.text} for p in initial]}
                system='Answer the question from supplied context. Return JSON only, no reasoning. answer is ONLY the minimal name, place, date, numeral or Yes/No, at most 40 words. Cite supporting passage IDs. If insufficient evidence, answerable=false, answer=null, evidence_ids=[].'
                messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}]
                count=adapter.token_count(messages)
                if count>8000 or count+1000>12288:raise ValueError('OFF context budget')
                raw,metadata=llm(messages,schema,1000)
                if metadata['finish_reason']!='stop':raise ValueError('OFF truncated')
                obj=json.loads(raw)
                if type(obj['answerable'])is not bool or not isinstance(obj['evidence_ids'],list) or not set(obj['evidence_ids'])<={p.id for p in initial}:raise ValueError('OFF invalid response')
                offanswer=obj['answer'] if obj['answerable'] else 'Unknown'
                if not isinstance(offanswer,str) or not offanswer.strip():raise ValueError('OFF empty answer')
                arms={'off':{'answer':offanswer,'context':[vars(p) for p in initial],'completed_sequential':False,'fallback':False,'rescue_rounds':0},
                      'dsrr':{**result,'context':[vars(p) for p in result['context']]}}
                atomic(target,{'status':'success','fingerprint':fp,'query_id':qid,'question':query,'initial_selection':selection,'initial_context':[vars(p) for p in initial],'arms':arms,'runtime_gold_access':'none'})
                print('completed',a.dataset,qid,{k:(v['answer'],v['rescue_rounds']) for k,v in arms.items()},flush=True)
            finally:
                adapter.close()
                with lock:active-=1
        try:
            with ThreadPoolExecutor(max_workers=a.workers) as ex:
                for offset in range(0,len(items),a.workers):list(ex.map(one,items[offset:offset+a.workers]))
        except Exception as e:
            atomic(folder/f'failed-{a.limit}.json',{'error':repr(e),'at':now(),'status':'protocol_failure'});raise
    finally:runtime_llm.close()
    # Gold evaluation starts only after every runtime item/arm is complete.
    from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
    answers={};gold={}
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.jsonl').read_text().splitlines():
        r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.official_gold_evidence.jsonl').read_text().splitlines():
        r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
    rows=[load(folder/'items'/f'{i["id"]}.json') for i in items];summaries={}
    for arm in ('off','dsrr'):
        em=QAExactMatch().calculate_metric_scores([answers[i['id']] for i in items],[r['arms'][arm]['answer'] for r in rows])[1];f1=QAF1Score().calculate_metric_scores([answers[i['id']] for i in items],[r['arms'][arm]['answer'] for r in rows])[1];per=[]
        for i,r,e,f in zip(items,rows,em,f1):
            result=r['arms'][arm];keys=[p['id'] for p in result['context']];g=gold[i['id']];initial={p['id'] for p in r['initial_context']}
            m={'id':i['id'],'em':e['ExactMatch'],'f1':f['F1'],'er':len(g&set(keys))/len(g),'fcr':int(g<=set(keys)),'initial_er':len(g&initial)/len(g),'initial_fcr':int(g<=initial)}
            for n in (1,2,5):m[f'recall_at_{n}']=len(g&set(keys[:n]))/len(g)
            m['coverage_at_5']=m['recall_at_5'];m['full_support_at_5']=int(g<=set(keys[:5]));per.append(m)
        summaries[arm]={k:sum(r[k] for r in per)/len(per) for k in per[0] if k!='id'}
        summaries[arm].update({'per_item':per,'avg_k':sum(len(r['arms'][arm]['context']) for r in rows)/len(rows),'rescue_rounds':sum(r['arms'][arm]['rescue_rounds'] for r in rows),
            'completed_sequential':sum(r['arms'][arm]['completed_sequential'] for r in rows),'fallback':sum(r['arms'][arm]['fallback'] for r in rows)})
    de=100*(summaries['dsrr']['em']-summaries['off']['em']);df=100*(summaries['dsrr']['f1']-summaries['off']['f1'])
    decision='passed'
    if a.limit>=10 and (de< -5.00000001 or df< -2.00000001):decision='hold_quality_regression'
    if a.limit>=10 and not summaries['dsrr']['completed_sequential']:decision='hold_no_component_completion'
    requests_saved=[load(p) for i in items for p in (folder/'generation-requests'/i['id']).glob('*.json')]
    usage={k:sum(x['metadata'].get(k,0) for x in requests_saved) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    summary={'at':now(),'dataset':a.dataset,'requested':a.limit,'completed':len(rows),'failed':0,'duplicates':0,'arms':summaries,'delta_em_pp':de,'delta_f1_pp':df,'decision':decision,'selection':'hold',
        'generation_unique_requests':sum(not x.get('reused_from') for x in requests_saved),'generation_usage':{k:sum(x['metadata'].get(k,0) for x in requests_saved if not x.get('reused_from')) for k in usage},'reused_success_items':sum(bool(r.get('reused_from')) for r in rows),'local_response_usage_including_copied_requests':usage,'retrieval_requests':sum(len(list((folder/'retrieval-requests'/i['id']).glob('*.json'))) for i in items),'workers':a.workers,'peak_concurrency':peak,'wall_seconds':time.monotonic()-start,'runtime_gold_access':'none','contract_sha256':fp}
    dest=folder/f'summary-{a.limit}.json';atomic(dest,summary)
    with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as f:f.write(f'\n- {now()} DSRR02-r1 {a.dataset} smoke-{a.limit} {len(rows)}/{a.limit}; `{dest}`; commit {cp["source_commit"]}; {decision}; EM/F1/ER/FCR/initialER/FCR/Recall1,2,5/coverage5/full5/K/calls/tokens/protocol; Gold runtime none.\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='arms'},indent=2),flush=True)
if __name__=='__main__':main()
