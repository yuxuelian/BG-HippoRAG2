#!/usr/bin/env python3
"""DSRR third component with config-driven thinking: ds_llm planner (thinking on),
generate_llm QA (thinking off). Plan review/repair are internal DSRR patches."""
import argparse,hashlib,json,os,subprocess,threading,time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
import requests,yaml
from runner_support import resolve_paths,index_fingerprint,parse_sealed_index_config,load_runtime_items
from hipporag import HippoRAG
from hipporag.utils.config_utils import BaseConfig
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.dsrr import DSRR,RescueSettings,Passage,object_schema
from hipporag.qa_rescue_adapter import HippoRescueAdapter
from hipporag.question_planner import QuestionPlanner
from hipporag.plan_review import review_request,repair_request,accepted,validate as validate_plan
from hipporag.thinking_config import component_generation_body
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
MODEL='Qwen3.5-9B-AWQ-4bit'
CHECKPOINT=ROOT/'SEF/outputs/modernbert_base_weight1/dense/modernbert-base-v4-recall-seed42-weight1-b16a8/checkpoint-step-00001742'
EXTERNAL_CAP=900
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def shared_models():
    cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']
    for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
        line=line.strip()
        if line and not line.startswith('#') and '=' in line:
            k,v=line.removeprefix('export ').split('=',1)
            if k.strip() in ('DS_API_KEY',):os.environ[k.strip()]=v.strip().strip('"\'')
    return cfg
class ReviewedPlanner:
    """decompose(thinking) -> review(thinking) -> one repair if rejected."""
    def __init__(self, planner, folder, qid, question, lock, budget):
        self.p=planner;self.folder=folder;self.qid=qid;self.question=question;self.lock=lock;self.budget=budget
    def used(self):
        # Count every sent record across all attempts/owners, not only this folder.
        return sum(len(list((ROOT/'experiment/experiment_results/diagnosis'/v).glob('*/planner-calls/*/*.json'))) for v in
            ('DSRR03-think','DSRR03-think-r1','DSRR03-think-r2','DSRR03-think-r3'))
    def record(self,kind,messages,schema,budget):
        request={'messages':messages,'schema':schema,'budget':budget,'kind':kind}
        path=self.folder/'planner-calls'/self.qid/f'{kind}.json'
        if path.exists():
            saved=load(path)
            if saved['status']!='responded' or saved['request']!=request:raise ValueError('Uncertain planner request; no automatic retry')
            return saved['raw'],saved['metadata']
        with self.lock:
            if self.used()>=self.budget:raise ValueError('External planner cap exhausted')
            atomic(path,{'status':'started','request':request})
        raw,meta=self.p.structured(messages,schema,budget,kind)
        atomic(path,{'status':'responded','request':request,'raw':raw,'metadata':meta})
        return raw,meta
    def __call__(self, messages, schema, budget):
        assert json.loads(messages[-1]['content'])=={'question':self.question}
        raw,meta=self.record('decompose',messages,schema,budget);plan=json.loads(raw)
        review_messages,review_schema=review_request(self.question,plan)
        rraw,rmeta=self.record('review',review_messages,review_schema,2000);review=json.loads(rraw);ok=accepted(review)
        final=plan
        if not ok:
            rep_messages,rep_schema=repair_request(self.question,plan,review)
            urep,umeta=self.record('repair',rep_messages,rep_schema,4000);candidate=json.loads(urep)
            if not validate_plan(candidate):raise ValueError('Invalid repaired plan')
            final=candidate
        self.trace={'decompose':plan,'review':review,'review_accepted':ok,'final_plan':final,'repaired':not ok,'planner_usage':{k:meta.get(k) for k in ('prompt_tokens','completion_tokens','total_tokens')}}
        return json.dumps(final,ensure_ascii=False),{**meta,'plan_review':{'accepted':ok,'repaired':not ok}}
def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True);p.add_argument('--limit',type=int,choices=(1,10,100),required=True);p.add_argument('--workers',type=int,default=5);p.add_argument('--preflight-only',action='store_true');a=p.parse_args()
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/DSRR03-think-r3':raise ValueError('Owned scripts only')
    models=shared_models();pc=models['ds_llm'];qc=models['generate_llm']
    planner_body=component_generation_body(pc.get('extra_body'),'planner');qa_body=component_generation_body(qc.get('extra_body'),'QA')
    assert planner_body['enable_thinking'] is True and qa_body['enable_thinking'] is False, 'Expected ds_llm thinking on and QA thinking off'
    folder=OWNER/a.dataset;paths=resolve_paths(a.dataset);items=load_runtime_items(paths['queries'],a.limit)
    cfg=parse_sealed_index_config(paths,a.dataset,folder/'index-llm-cache')
    cfg.qa_top_k=15;cfg.qa_dense_top_k=5;cfg.qa_dense_candidate_top_k=30
    cfg.reranker_base_url='http://127.0.0.1:12002/v1';cfg.reranker_model_name='bge-reranker-v2-m3'
    cfg.qa_tokenizer_url='http://127.0.0.1:12030/tokenize';cfg.llm_extra_body=qa_body
    initial_root=ROOT/'experiment/experiment_results/diagnosis/DP02'/a.dataset
    initial_cp=load(initial_root/'contract.json')
    if initial_cp['index_fingerprint']!=index_fingerprint(paths):raise ValueError('Initial snapshot index mismatch')
    cp={'candidate':'DSRR03-think','dataset':a.dataset,'index_fingerprint':index_fingerprint(paths),'runtime_sha256':sha(paths['queries']),
        'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [*Path(__file__).parent.glob('*.py'),ROOT/'src/hipporag/dsrr.py',ROOT/'src/hipporag/qa_rescue.py',ROOT/'src/hipporag/qa_rescue_adapter.py',ROOT/'src/hipporag/question_planner.py',ROOT/'src/hipporag/plan_review.py',ROOT/'src/hipporag/thinking_config.py',ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/passage_rerank.py']},
        'initial_native':15,'initial_dense':5,'raw_dense':30,'native_keep':5,'dense_filter':False,
        'planner_model':pc['chat_model'],'planner_endpoint':pc['api_base'],'planner_thinking':planner_body['enable_thinking'],'planner_max_tokens':pc.get('max_tokens'),
        'qa_model':qc['chat_model'],'qa_thinking':qa_body['enable_thinking'],'qa_endpoint':'http://127.0.0.1:9999/v1','tokenizer':cfg.qa_tokenizer_url,
        'initial_snapshot_contract_sha256':sha(initial_root/'contract.json'),'external_call_cap':EXTERNAL_CAP,'arms':['off','dsrr'],'runtime_gold_access':'none'}
    fp=digest(cp)
    execution_cp=cp
    if (folder/'contract.json').exists():
        prior_cp=load(folder/'contract.json');ignored={'source_commit','source_sha256'}
        if {k:v for k,v in prior_cp.items() if k not in ignored}!={k:v for k,v in cp.items() if k not in ignored}:raise ValueError('Result-defining contract changed')
        for rel,h in prior_cp['source_sha256'].items():
            if sha(ROOT/rel)!=h:raise ValueError('Original runtime source changed: '+rel)
        cp=prior_cp;fp=digest(cp)
    else:atomic(folder/'contract.json',cp)
    atomic(folder/f'resume-execution-{a.limit}.json',{'at':now(),'execution_contract':execution_cp,'original_contract_sha256':fp,'allowed_change':'accounting/resume only; model/method/budget unchanged','external_cap_global':EXTERNAL_CAP})
    if a.limit>1 and not (folder/'summary-1.json').exists():raise ValueError('Missing smoke1')
    if a.limit==100 and load(folder/'summary-10.json')['decision']!='passed':raise ValueError('Failed smoke10')
    statuses={}
    for url,model in [('http://127.0.0.1:9999/v1/models',MODEL),('http://127.0.0.1:12002/v1/models','bge-reranker-v2-m3')]:
        r=requests.get(url,timeout=10,allow_redirects=False);r.raise_for_status();statuses[url]=r.json();assert model in [m['id'] for m in r.json()['data']]
    atomic(folder/f'preflight-{a.limit}.json',{'at':now(),'services':statuses,'planner_effective':{k:planner_body[k] for k in ('enable_thinking','chat_template_kwargs')},'qa_effective':{k:qa_body[k] for k in ('enable_thinking','chat_template_kwargs')},'cap':EXTERNAL_CAP,'workers':a.workers})
    if a.preflight_only:print('PREFLIGHT',a.dataset,fp);return
    start=time.monotonic();lock=threading.Lock();active=0;peak=0
    runtime_cfg=BaseConfig(llm_name=MODEL,llm_base_url='http://127.0.0.1:9999/v1',max_new_tokens=1000,temperature=0,max_retry_attempts=0,llm_extra_body=qa_body,llm_cache_dir=str(folder/'qa-llm-cache'))
    runtime_llm=CacheOpenAI.from_experiment_config(runtime_cfg)
    try:
      with HippoRAG(global_config=cfg) as rag:
        rag.qa_llm=runtime_llm;rag.extraction_llm=runtime_llm
        if rag.rerank_filter is not None:rag.rerank_filter.llm_infer_fn=runtime_llm.infer
        if not rag.ready_to_retrieve:rag.prepare_retrieval_objects()
        cfg.llm_name=MODEL
        reuse_root=ROOT/'experiment/experiment_results/diagnosis/DSRR03-think-r2'/a.dataset
        def one(item):
            nonlocal active,peak
            target=folder/'items'/f'{item["id"]}.json'
            if target.exists():
                x=load(target)
                if x['status']=='success' and x['fingerprint']==fp:return
                if x['status']=='failed' and x['fingerprint']==fp:
                    permit=folder/'retry-authorizations'/f'{item["id"]}.json'
                    if not permit.exists():raise ValueError('Failed item requires explicit retry authorization')
                    archive=folder/'retry-history'/f'{item["id"]}.json'
                    if archive.exists():raise ValueError('Retry already attempted; no automatic second retry')
                    atomic(archive,x);target.unlink()
                else:raise ValueError('Invalid recovered success')
            prior=reuse_root/'items'/f'{item["id"]}.json'
            if prior.exists():
                saved=load(prior)
                if saved.get('status')=='success' and saved.get('question')==item['question']:
                    # Reuse identical initial evidence and QA answers; plans came from the same
                    # thinking planner with the same inputs, only the max-token budget changed.
                    atomic(target,{**saved,'fingerprint':fp,'reused_from':str(prior),
                                   'reuse_note':'prior thinking plan succeeded (finish_reason=stop); larger budget only affects previously truncated items'})
                    print('reused',a.dataset,item['id'],flush=True);return
            with lock:active+=1;peak=max(peak,active)
            adapter=HippoRescueAdapter(rag);qid=item['id'];query=item['question']
            planner=QuestionPlanner(pc['chat_model'],pc['api_base'],'DS_API_KEY',timeout=float(pc.get('timeout',120)),extra_body=planner_body)
            rp=ReviewedPlanner(planner,folder,qid,query,lock,EXTERNAL_CAP)
            try:
                saved=load(initial_root/'initial'/f'{qid}.json');assert saved['fingerprint']==digest(initial_cp)
                initial=[Passage(**q) for q in saved['passages']];selection=saved['selection']
                atomic(folder/'initial'/f'{qid}.json',{'fingerprint':fp,'query_id':qid,'passages':[vars(q) for q in initial],'selection':selection,'source_sha256':sha(initial_root/'initial'/f'{qid}.json')})
                def llm(messages,schema,budget):
                    req={'messages':messages,'schema':schema,'budget':budget,'model':MODEL};h=digest(req);path=folder/'qa-requests'/qid/f'{h}.json'
                    if path.exists():
                        x=load(path)
                        if x['status']!='responded' or x['request']!=req:raise ValueError('Uncertain QA request')
                        return x['raw'],{**x['metadata'],'reused':True}
                    atomic(path,{'status':'started','request':req});raw,meta=adapter.llm(messages,schema,budget)
                    atomic(path,{'status':'responded','request':req,'raw':raw,'metadata':meta});return raw,meta
                def retrieve(seed,round_number):
                    h=digest({'seed':seed,'round':round_number});path=folder/'retrieval-requests'/qid/f'{h}.json'
                    if path.exists():
                        x=load(path)
                        if x['status']!='success':raise ValueError('Incomplete retrieval')
                        return [Passage(**q) for q in x['passages']]
                    atomic(path,{'status':'started','seed':seed,'round':round_number,'sef_enabled':False})
                    passages=adapter.retrieve(seed,round_number)
                    atomic(path,{'status':'success','seed':seed,'round':round_number,'passages':[vars(q) for q in passages],'sef_enabled':False})
                    return passages
                events=[]
                def emit(e):events.append(e);atomic(folder/'traces/dsrr'/f'{qid}.json',{'fingerprint':fp,'events':events})
                result=DSRR(llm,retrieve,adapter.token_count,RescueSettings(plan_tokens=int(pc.get('max_tokens',10000)),answer_tokens=1200,seed_tokens=1200),emit,planner=rp).run(query,initial)
                schema=object_schema({'answerable':{'type':'boolean'},'answer':{'anyOf':[{'type':'string'},{'type':'null'}]},'evidence_ids':{'type':'array','items':{'type':'string','enum':[q.id for q in initial]}}})
                data={'original_question':query,'current_question':query,'completed_qa':[],'context_all':[{'passage_id':q.id,'text':q.text} for q in initial]}
                system='Answer the question from supplied context. Return JSON only, no reasoning. answer is ONLY the minimal name, place, date, numeral or Yes/No, at most 40 words. Cite supporting passage IDs. If insufficient evidence, answerable=false, answer=null, evidence_ids=[].'
                messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}]
                count=adapter.token_count(messages)
                if count>8000 or count+1000>12288:raise ValueError('OFF context budget')
                raw,metadata=llm(messages,schema,1000)
                if metadata['finish_reason']!='stop':raise ValueError('OFF truncated')
                obj=json.loads(raw)
                if type(obj['answerable'])is not bool or not isinstance(obj['evidence_ids'],list) or not set(obj['evidence_ids'])<={q.id for q in initial}:raise ValueError('OFF invalid')
                offanswer=obj['answer'] if obj['answerable'] else 'Unknown'
                if not isinstance(offanswer,str) or not offanswer.strip():raise ValueError('OFF empty')
                arms={'off':{'answer':offanswer,'context':[vars(q) for q in initial],'completed_sequential':False,'fallback':False,'rescue_rounds':0},
                      'dsrr':{**result,'context':[vars(q) for q in result['context']]}}
                atomic(target,{'status':'success','fingerprint':fp,'query_id':qid,'question':query,'initial_selection':selection,'initial_context':[vars(q) for q in initial],'plan_trace':rp.trace,'arms':arms,'runtime_gold_access':'none'})
                print('completed',a.dataset,qid,'repaired',rp.trace['repaired'],{k:(v['answer'],v['rescue_rounds']) for k,v in arms.items()},flush=True)
            finally:
                planner.close();adapter.close()
                with lock:active-=1
        def guarded(item):
            try:one(item)
            except Exception as e:
                atomic(folder/'items'/f'{item["id"]}.json',{'status':'failed','query_id':item['id'],'error':repr(e),'fingerprint':fp,'at':now()})
                print('item_failed',a.dataset,item['id'],repr(e),flush=True)
        try:
            with ThreadPoolExecutor(max_workers=a.workers) as ex:
                for offset in range(0,len(items),a.workers):list(ex.map(guarded,items[offset:offset+a.workers]))
        except Exception as e:
            atomic(folder/f'failed-{a.limit}.json',{'error':repr(e),'at':now(),'status':'protocol_failure'});raise
    finally:runtime_llm.close()
    from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
    answers={};gold={}
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.jsonl').read_text().splitlines():
        r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.official_gold_evidence.jsonl').read_text().splitlines():
        r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
    for i in items:
        assert (folder/'items'/f'{i["id"]}.json').exists(), i['id']
    allrows=[load(folder/'items'/f'{i["id"]}.json') for i in items]
    failed_ids=[r['query_id'] for r in allrows if r['status']!='success']
    rows=[r for r in allrows if r['status']=='success']
    ok_ids=[r['query_id'] for r in rows];summaries={}
    for arm in ('off','dsrr'):
        em=QAExactMatch().calculate_metric_scores([answers[i] for i in ok_ids],[r['arms'][arm]['answer'] for r in rows])[1];f1=QAF1Score().calculate_metric_scores([answers[i] for i in ok_ids],[r['arms'][arm]['answer'] for r in rows])[1];per=[]
        for i,r,e,f in zip(ok_ids,rows,em,f1):
            g=gold[i];keys=[q['id'] for q in r['arms'][arm]['context']];initial={q['id'] for q in r['initial_context']}
            m={'id':i,'em':e['ExactMatch'],'f1':f['F1'],'er':len(g&set(keys))/len(g),'fcr':int(g<=set(keys)),'initial_er':len(g&initial)/len(g),'initial_fcr':int(g<=initial)}
            for n in (1,2,5):m[f'recall_at_{n}']=len(g&set(keys[:n]))/len(g)
            per.append(m)
        summaries[arm]={k:sum(r[k] for r in per)/len(per) for k in per[0] if k!='id'}
        summaries[arm].update({'per_item':per,'avg_k':sum(len(r['arms'][arm]['context']) for r in rows)/len(rows),'rescue_rounds':sum(r['arms'][arm]['rescue_rounds'] for r in rows),'completed_sequential':sum(r['arms'][arm]['completed_sequential'] for r in rows),'fallback':sum(r['arms'][arm]['fallback'] for r in rows)})
    de=100*(summaries['dsrr']['em']-summaries['off']['em']);df=100*(summaries['dsrr']['f1']-summaries['off']['f1'])
    decision='passed'
    if a.limit>=10 and (de< -5.00000001 or df< -2.00000001):decision='hold_quality_regression'
    if a.limit>=10 and not summaries['dsrr']['completed_sequential']:decision='hold_no_component_completion'
    planner_calls=[load(p) for p in (folder/'planner-calls').glob('*/*.json')];qa_calls=[load(p) for i in items for p in (folder/'qa-requests'/i['id']).glob('*.json')]
    planner_received=[x for x in planner_calls if x.get('status')=='responded' and isinstance(x.get('metadata'),dict)]
    qa_received=[x for x in qa_calls if x.get('status')=='responded' and isinstance(x.get('metadata'),dict)]
    pu={k:sum(x['metadata'].get(k) or 0 for x in planner_received) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    qu={k:sum(x['metadata'].get(k) or 0 for x in qa_received) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    planner_unknown=len(planner_calls)-len(planner_received)
    qa_unknown=len(qa_calls)-len(qa_received)
    if failed_ids:decision='needs_review_incomplete_items'
    summary={'at':now(),'candidate':'DSRR03-think-r3','dataset':a.dataset,'stage':f'smoke-{a.limit}','requested':a.limit,'completed':len(rows),'failed':len(failed_ids),'failed_ids':failed_ids,'duplicates':0,'arms':summaries,'delta_em_pp':de,'delta_f1_pp':df,'decision':decision,'selection':'hold',
        'planner_effective_thinking':planner_body['enable_thinking'],'qa_effective_thinking':qa_body['enable_thinking'],
        'planner_calls':len(planner_calls),'planner_received':len(planner_received),'planner_usage_unknown_calls':planner_unknown,'planner_usage_known':pu,
        'planner_usage':pu,'qa_unique_requests':len(qa_calls),'qa_usage_unknown_calls':qa_unknown,'qa_usage':qu,
        'quality_denominator':len(rows),'quality_scope':'success-only descriptive; gate incomplete if any failure',
        'reused_success_items':sum(bool(r.get('reused_from')) for r in rows),
        'repaired_plans':sum(1 for r in rows if r['plan_trace']['repaired']),'review_rejected':sum(1 for r in rows if not r['plan_trace']['review_accepted']),'rescue_retrieval_requests':sum(len(list((folder/'retrieval-requests'/i['id']).glob('*.json'))) for i in items),
        'workers':a.workers,'peak_concurrency':peak,'wall_seconds':time.monotonic()-start,'runtime_gold_access':'none','external_cap':EXTERNAL_CAP,'contract_sha256':fp}
    dest=folder/f'summary-{a.limit}.json';atomic(dest,summary)
    with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as f:f.write(f'\n- {now()} DSRR03-think-r3 {a.dataset} smoke-{a.limit} {len(rows)}/{a.limit}; `{dest}`; {decision}; planner thinking={planner_body["enable_thinking"]}, QA thinking={qa_body["enable_thinking"]}; EM/F1/ER/FCR/Recall/calls/tokens; runtime Gold none.\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='arms'},indent=2),flush=True)
if __name__=='__main__':main()
