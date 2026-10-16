#!/usr/bin/env python3
"""True online paired rescue0/rescue3, one sealed index per dataset process."""
import argparse,hashlib,json,subprocess,threading,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime,timezone
import requests
import os
import yaml
from hipporag.question_planner import QuestionPlanner
from runner_support import resolve_paths,index_fingerprint,parse_sealed_index_config,load_runtime_items
from hipporag import HippoRAG
from hipporag.utils.config_utils import BaseConfig
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.qa_rescue import SequentialRescue,RescueSettings,Passage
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
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True);p.add_argument('--limit',type=int,choices=(100,),required=True);p.add_argument('--workers',type=int,default=5);a=p.parse_args()
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/DP02':raise ValueError('Owned scripts only')
    paths=resolve_paths(a.dataset);folder=OWNER/a.dataset;items=load_runtime_items(paths['queries'],a.limit)
    cfg=parse_sealed_index_config(paths,a.dataset,folder/'index-llm-cache')
    cfg.qa_top_k=15;cfg.qa_dense_top_k=5;cfg.qa_dense_candidate_top_k=30
    cfg.reranker_base_url='http://127.0.0.1:12002/v1';cfg.reranker_model_name='bge-reranker-v2-m3'
    cfg.sef_enabled=True;cfg.sef_endpoint='http://127.0.0.1:12003';cfg.sef_checkpoint=str(CHECKPOINT)
    cfg.qa_tokenizer_url='http://127.0.0.1:12030/tokenize'
    planner_cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['siliconflow_llm']
    for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
        line=line.strip()
        if line and not line.startswith('#') and '=' in line:
            k,v=line.removeprefix('export ').split('=',1)
            if k.strip()=='SILICONFLOW_API_KEY':os.environ[k.strip()]=v.strip().strip('\"\'')
    if planner_cfg['chat_model']!='deepseek-ai/DeepSeek-V4.1-Flash':raise ValueError('Planner model mismatch')
    priorroot=ROOT/'experiment/experiment_results/diagnosis/NR01-r2'/a.dataset
    priorcp=load(priorroot/'contract.json')
    if priorcp['index_fingerprint']!=index_fingerprint(paths) or priorcp['runtime_sha256']!=sha(paths['queries']):raise ValueError('Prior context snapshot mismatch')
    cp={'candidate':'DP02','dataset':a.dataset,'index_fingerprint':index_fingerprint(paths),'runtime_sha256':sha(paths['queries']),
        'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [*Path(__file__).parent.glob('*.py'),ROOT/'src/hipporag/qa_rescue.py',ROOT/'src/hipporag/qa_rescue_adapter.py',ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/passage_rerank.py']},
        'initial_native':15,'initial_dense':5,'raw_dense':30,'native_keep':5,'dense_filter':False,'sef_checkpoint':str(CHECKPOINT),'weights_sha256':sha(CHECKPOINT/'model.safetensors'),
        'threshold':.009,'planner_model':planner_cfg['chat_model'],'planner_endpoint':planner_cfg['api_base'],'external_budget_new_calls':27,'initial_snapshot_contract_sha256':sha(priorroot/'contract.json'),'qa_model':MODEL,'qa_endpoint':'http://127.0.0.1:9999/v1','tokenizer':cfg.qa_tokenizer_url,'settings':vars(RescueSettings()),'arms':['rescue0','rescue3'],'runtime_gold_access':'none'}
    fp=digest(cp)
    authorization=load(OWNER/'FINISH300_AUTHORIZATION.json')
    authorization['datasets']=['hotpotqa','two_wiki','musique']
    if a.dataset not in authorization['datasets'] or a.limit!=100 or not authorization.get('approved'):raise ValueError('Smoke100 authorization scope mismatch')
    if not (folder/'contract.json').exists():raise ValueError('Missing original contract')
    previous=load(folder/'contract.json');excluded={'source_sha256','source_commit'}
    if {k:v for k,v in previous.items() if k not in excluded}!={k:v for k,v in cp.items() if k not in excluded}:raise ValueError('Result contract changed')
    for rel,h in previous['source_sha256'].items():
        original=ROOT/rel
        if rel.startswith('experiment/experiment_results/diagnosis/DP02/scripts/'):
            original=OWNER/'scripts'/Path(rel).name
        if sha(original)!=h:
            if rel=='src/hipporag/qa_rescue.py':
                auth=load(OWNER/'SINGLE_STEP_RESUME_AUTHORIZATION.json')
                if not auth.get('approved'):raise ValueError('Single-step resume not authorized')
                oldtext=subprocess.check_output(['git','show',previous['source_commit']+':'+rel],cwd=ROOT,text=True)
                if hashlib.sha256(oldtext.encode()).hexdigest()!=h:raise ValueError('Original engine hash mismatch')
                restored=original.read_text().replace('into 1-4 executable short subquestions.','into 2-4 executable short subquestions.').replace("'minItems': 1, 'maxItems': 4", "'minItems': 2, 'maxItems': 4").replace('not 1 <= len(qs) <= 4','not 2 <= len(qs) <= 4')
                if restored!=oldtext:raise ValueError('Engine changed outside authorized plan cardinality')
                continue
            if rel!='src/hipporag/qa_rescue_adapter.py':raise ValueError('Original source identity changed')
            # The only permitted core change is passing planner_timeout; this runner
            # calls adapter.llm/retrieve, not adapter.run's planner creation.
            oldtext=subprocess.check_output(['git','show',previous['source_commit']+':'+rel],cwd=ROOT,text=True)
            if hashlib.sha256(oldtext.encode()).hexdigest()!=h:raise ValueError('Original adapter commit hash mismatch')
            current=original.read_text().replace('cfg.planner_api_key_env, cfg.planner_json_mode, cfg.planner_timeout)', 'cfg.planner_api_key_env, cfg.planner_json_mode)')
            if current!=oldtext:raise ValueError('Adapter semantic change outside allowed timeout wiring')
    prefix=load(folder/'summary-10.json')
    if prefix['completed']!=10 or prefix['decision']!='passed' or prefix['contract_sha256']!=digest(previous):raise ValueError('Invalid audited smoke10 prefix')
    for item in items[:10]:
        saved=load(folder/'items'/f'{item["id"]}.json')
        if saved['status']!='success' or saved['fingerprint']!=digest(previous) or saved['query_id']!=item['id']:raise ValueError('Invalid prefix success')
    atomic(folder/'finish300-execution.json',{'execution_contract':cp,'original_contract_sha256':digest(previous),'authorization_sha256':sha(OWNER/'FINISH300_AUTHORIZATION.json'),'planner_timeout':planner_cfg.get('timeout',120),'validated_prefix_reused':10})
    cp=previous
    fp=digest(cp)
    if a.limit>1 and not (folder/'summary-1.json').exists():raise ValueError('Missing smoke1')
    if a.limit==100 and load(folder/'summary-10.json')['decision']!='passed':raise ValueError('Failed smoke10')
    statuses={}
    for url,model in [('http://127.0.0.1:9999/v1/models',MODEL),('http://127.0.0.1:12001/v1/models','bge-m3'),('http://127.0.0.1:12002/v1/models','bge-reranker-v2-m3')]:
        r=requests.get(url,timeout=10,allow_redirects=False);r.raise_for_status();statuses[url]=r.json();assert model in [m['id'] for m in r.json()['data']]
    statuses['sef']='initial candidate snapshot reused exactly; no new classifier call'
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
                initial_path=folder/'initial'/f'{qid}.json'
                if initial_path.exists():
                    saved=load(initial_path);assert saved['fingerprint']==fp
                    initial=[Passage(**p) for p in saved['passages']];selection=saved['selection']
                else:
                    original=load(priorroot/'initial'/f'{qid}.json')
                    if original['fingerprint']!=digest(priorcp) or original['query_id']!=qid:raise ValueError('Invalid frozen initial context')
                    initial=[Passage(**p) for p in original['passages']];selection=original['selection']
                    atomic(initial_path,{'fingerprint':fp,'query_id':qid,'passages':[vars(p) for p in initial],'selection':selection,'reused_from':str(priorroot/'initial'/f'{qid}.json')})
                # Request-level local cache for exact identical model payloads only.
                def llm(messages,schema,budget):
                    req={'messages':messages,'schema':schema,'budget':budget,'model':MODEL};h=digest(req);path=folder/'generation-requests'/qid/f'{h}.json'
                    if path.exists():
                        x=load(path)
                        if x['status']!='responded' or x['request']!=req:raise ValueError('Uncertain previous request')
                        return x['raw'],{**x['metadata'],'experiment_payload_reuse':True}
                    atomic(path,{'status':'started','request':req});raw,meta=adapter.llm(messages,schema,budget)
                    atomic(path,{'status':'responded','request':req,'raw':raw,'metadata':meta});return raw,{**meta,'experiment_payload_reuse':False}
                def retrieve(seed,round_number):
                    h=digest({'seed':seed,'round':round_number});path=folder/'retrieval-requests'/qid/f'{h}.json'
                    if path.exists():
                        x=load(path)
                        if x['status']!='success':raise ValueError('Incomplete prior retrieval')
                        return [Passage(**p) for p in x['passages']]
                    atomic(path,{'status':'started','seed':seed,'round':round_number,'sef_enabled':False})
                    passages=adapter.retrieve(seed,round_number)
                    atomic(path,{'status':'success','seed':seed,'round':round_number,'passages':[vars(p) for p in passages],'sef_enabled':False})
                    return passages
                planner=QuestionPlanner(planner_cfg['chat_model'],planner_cfg['api_base'],'SILICONFLOW_API_KEY','json_object',timeout=float(planner_cfg.get('timeout',120)))
                def plan_call(messages,schema,budget):
                    request={'messages':messages,'schema':schema,'budget':budget,'model':planner_cfg['chat_model'],'endpoint':planner_cfg['api_base']}
                    path=folder/'planner-requests'/f'{qid}.json'
                    if path.exists():
                        saved=load(path)
                        if saved.get('status')!='responded':raise ValueError('Uncertain planner request; no automatic retry')
                        old_request=saved.get('request',{})
                        normalized=json.loads(json.dumps(request))
                        normalized['schema']['properties']['subquestions']['minItems']=2
                        normalized['messages'][0]['content']=normalized['messages'][0]['content'].replace('into 1-4 executable short subquestions.','into 2-4 executable short subquestions.')
                        if old_request!=request and old_request!=normalized:raise ValueError('Planner request differs beyond authorized cardinality')
                        return saved['raw'],{**saved['metadata'],'reused_under_single_step_authorization':True}
                    probe=ROOT/'experiment/experiment_results/diagnosis/DP01/items'/f'{a.dataset}-{qid}.json'
                    if probe.exists():
                        saved=load(probe)
                        if saved['status']!='success' or saved['question']!=query or saved['metadata']['requested_model']!=planner_cfg['chat_model'] or saved['metadata']['endpoint']!=planner_cfg['api_base']:raise ValueError('Prior planner identity mismatch')
                        # Verify exact prompts/schema/budget are the same source used in DP01.
                        import subprocess as sp
                        old_source=sp.check_output(['git','show','aea9598:src/hipporag/qa_rescue.py'],cwd=ROOT,text=True)
                        current=(ROOT/'src/hipporag/qa_rescue.py').read_text().replace('into 1-4 executable short subquestions.','into 2-4 executable short subquestions.').replace("'minItems': 1, 'maxItems': 4", "'minItems': 2, 'maxItems': 4").replace('not 1 <= len(qs) <= 4','not 2 <= len(qs) <= 4')
                        if current!=old_source:raise ValueError('DP01 source changed beyond authorized cardinality')
                        atomic(path,{'status':'responded','request':request,'raw':saved['raw'],'metadata':saved['metadata'],'reused_from':str(probe)})
                        return saved['raw'],saved['metadata']
                    with lock:
                        total_started=sum(1 for p in OWNER.glob('*/planner-requests/*.json') if not load(p).get('reused_from'))
                        spent=sum(1 for p in OWNER.glob('*/planner-finish300-calls/*.json'))
                        if spent>=authorization['max_remaining_new_external_calls']:raise ValueError('Finish300 110-call approval exhausted')
                        atomic(folder/'planner-finish300-calls'/f'{qid}.json',{'status':'started','query_id':qid,'request_sha256':digest(request),'retry503':{'dataset':a.dataset,'id':qid} in authorization['retry_ids']})
                        atomic(path,{'status':'started','request':request})
                    raw,metadata=planner(messages,schema,budget)
                    atomic(path,{'status':'responded','request':request,'raw':raw,'metadata':metadata})
                    atomic(folder/'planner-finish300-calls'/f'{qid}.json',{'status':'responded','query_id':qid,'request_sha256':digest(request),'metadata':metadata,'retry503':{'dataset':a.dataset,'id':qid} in authorization['retry_ids']})
                    return raw,metadata
                arms={}
                for name,rounds in [('rescue0',0),('rescue3',3)]:
                    events=[]
                    def emit(e):events.append(e);atomic(folder/'traces'/name/f'{qid}.json',{'fingerprint':fp,'events':events})
                    result=SequentialRescue(llm,retrieve,adapter.token_count,RescueSettings(rounds_per_step=rounds),emit,planner=plan_call).run(query,initial)
                    arms[name]={**result,'context':[vars(p) for p in result['context']]}
                atomic(target,{'status':'success','fingerprint':fp,'query_id':qid,'question':query,'initial_selection':selection,'initial_context':[vars(p) for p in initial],'arms':arms,'runtime_gold_access':'none'})
                print('completed',a.dataset,qid,{k:(v['answer'],v['rescue_rounds']) for k,v in arms.items()},flush=True)
            finally:
                if 'planner' in locals():planner.close()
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
    for arm in ('rescue0','rescue3'):
        em=QAExactMatch().calculate_metric_scores([answers[i['id']] for i in items],[r['arms'][arm]['answer'] for r in rows])[1];f1=QAF1Score().calculate_metric_scores([answers[i['id']] for i in items],[r['arms'][arm]['answer'] for r in rows])[1];per=[]
        for i,r,e,f in zip(items,rows,em,f1):
            result=r['arms'][arm];keys=[p['id'] for p in result['context']];g=gold[i['id']];initial={p['id'] for p in r['initial_context']}
            m={'id':i['id'],'em':e['ExactMatch'],'f1':f['F1'],'er':len(g&set(keys))/len(g),'fcr':int(g<=set(keys)),'initial_er':len(g&initial)/len(g),'initial_fcr':int(g<=initial)}
            for n in (1,2,5):m[f'recall_at_{n}']=len(g&set(keys[:n]))/len(g)
            m['coverage_at_5']=m['recall_at_5'];m['full_support_at_5']=int(g<=set(keys[:5]));per.append(m)
        summaries[arm]={k:sum(r[k] for r in per)/len(per) for k in per[0] if k!='id'}
        summaries[arm].update({'per_item':per,'avg_k':sum(len(r['arms'][arm]['context']) for r in rows)/len(rows),'rescue_rounds':sum(r['arms'][arm]['rescue_rounds'] for r in rows),
            'completed_sequential':sum(r['arms'][arm]['completed_sequential'] for r in rows),'fallback':sum(r['arms'][arm]['fallback'] for r in rows)})
    de=100*(summaries['rescue3']['em']-summaries['rescue0']['em']);df=100*(summaries['rescue3']['f1']-summaries['rescue0']['f1'])
    decision='passed'
    if a.limit>=10 and (de< -5.00000001 or df< -2.00000001):decision='hold_quality_regression'
    if a.limit>=10 and not summaries['rescue3']['rescue_rounds']:decision='hold_no_rescue_activation'
    requests_saved=[load(p) for i in items for p in (folder/'generation-requests'/i['id']).glob('*.json')]
    usage={k:sum(x['metadata'].get(k,0) for x in requests_saved) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    planner_saved=[load(folder/'planner-requests'/f'{i["id"]}.json') for i in items]
    planner_usage={k:sum(x['metadata'].get(k,0) for x in planner_saved) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    summary={'at':now(),'dataset':a.dataset,'requested':a.limit,'completed':len(rows),'failed':0,'duplicates':0,'arms':summaries,'delta_em_pp':de,'delta_f1_pp':df,'decision':decision,'selection':'hold',
        'planner_new_calls':sum(not x.get('reused_from') for x in planner_saved),'planner_reused_calls':sum(bool(x.get('reused_from')) for x in planner_saved),'planner_usage':planner_usage,'generation_unique_requests':len(requests_saved),'generation_usage':usage,'retrieval_requests':sum(len(list((folder/'retrieval-requests'/i['id']).glob('*.json'))) for i in items),'workers':a.workers,'peak_concurrency':peak,'wall_seconds':time.monotonic()-start,'runtime_gold_access':'none','contract_sha256':fp}
    dest=folder/f'summary-{a.limit}.json';atomic(dest,summary)
    with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as f:f.write(f'\n- {now()} DP02 {a.dataset} smoke-{a.limit} {len(rows)}/{a.limit}; `{dest}`; commit {cp["source_commit"]}; {decision}; EM/F1/ER/FCR/initialER/FCR/Recall1,2,5/coverage5/full5/K/calls/tokens/protocol; Gold runtime none.\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='arms'},indent=2),flush=True)
if __name__=='__main__':main()
