#!/usr/bin/env python3
"""ABL01 full8-arm factorial: global one-shot planner, sealed dataset-local index.

Runtime never reads Gold. Every request/status/success is persisted before scoring.
"""
import argparse,hashlib,json,os,subprocess,threading,time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime,timezone
import fcntl,httpx,yaml
from runner_support import resolve_paths,index_fingerprint,parse_sealed_index_config,load_runtime_items
from hipporag import HippoRAG
from hipporag.utils.config_utils import BaseConfig
from hipporag.qa_rescue import Passage,merge_passages,select_initial,ProtocolError
from hipporag.dsrr import DSRR,RescueSettings,object_schema,ProtocolError as DSRRProtocolError
from hipporag.qa_rescue_adapter import HippoRescueAdapter
from hipporag.question_planner import QuestionPlanner
from hipporag.thinking_config import component_generation_body
from service_support import ensure_sef

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
CHECKPOINT=ROOT/'SEF/outputs/modernbert_base_weight1/dense/modernbert-base-v4-recall-seed42-weight1-b16a8/checkpoint-step-00001742'
CONDITIONS=('C001','C101','C011','C111')
MODEL='Qwen3.5-9B-AWQ-4bit'
def now():return datetime.now(timezone.utc).isoformat()
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
@contextmanager
def filelock(path):
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('a') as f:
  fcntl.flock(f,fcntl.LOCK_EX)
  try:yield
  finally:fcntl.flock(f,fcntl.LOCK_UN)
def bits(condition):return tuple(c=='1' for c in condition[1:])
def initial_for(native,dense,dcd,sef,score):
 return select_initial(native[:15] if dcd else native[:20],dense[:5] if dcd else [],5,score if sef else None,.009)
def post_cached(path,url,payload,client):
 request={'url':url,'payload':payload};h=digest(request)
 if path.exists():
  r=load(path)
  if r.get('request_sha256')!=h:raise ProtocolError('Request hash changed')
  if r.get('status')!='responded':raise ProtocolError('Uncertain previous request; no automatic retry')
 else:
  atomic(path,{'status':'started','request_sha256':h,'request':request,'at':now()});start=time.monotonic()
  response=client.post(url,json=payload)
  r={'status':'responded','request_sha256':h,'request':request,'http_status':response.status_code,'raw':response.text,'seconds':time.monotonic()-start,'at':now()};atomic(path,r)
 if r['http_status']!=200:raise ProtocolError(f'HTTP failure {r["http_status"]}; inspect {path}')
 return json.loads(r['raw'])
def generation(client,url,model,body,messages,schema,budget,path):
 payload={**body,'model':model,'messages':messages,'temperature':0,'max_tokens':budget,'response_format':{'type':'json_schema','json_schema':{'name':'ablation_answer','strict':True,'schema':schema}}}
 obj=post_cached(path,url+'/chat/completions',payload,client)
 if len(obj.get('choices',[]))!=1 or 'usage' not in obj:raise ProtocolError('Missing model choice/usage')
 choice=obj['choices'][0];text=choice['message'].get('content')
 meta={**obj['usage'],'finish_reason':choice.get('finish_reason'),'requested_model':model,'response_model':obj.get('model'),'response_id':obj.get('id'),'effective_thinking':body['enable_thinking']}
 if not isinstance(text,str):raise ProtocolError('Missing final content')
 return text,meta

class PlannerUnavailable(RuntimeError):
 """Single-shot external request unavailable; never automatically resent."""

def isolated_item_failure(error):
 item_errors=(' did not finish normally','Non-JSON model response','Invalid response fields','Invalid answer schema',
              'Invalid supporting passage IDs','Invalid abstention passage IDs','Invalid failure feedback',
              'Success cannot have failure type','Invalid resolution','Invalid route','Invalid search seed')
 return isinstance(error,PlannerUnavailable) or (isinstance(error,(ProtocolError,DSRRProtocolError)) and any(s in str(error) for s in item_errors))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True);ap.add_argument('--workers',type=int,default=5);ap.add_argument('--preflight-only',action='store_true');a=ap.parse_args()
 if OWNER!=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only':raise ValueError('Owned copy only')
 auth=load(OWNER/'AUTHORIZATION.json')
 if not auth['approved'] or auth['max_new_external_calls']!=3000:raise ValueError('Missing3000 authorization')
 shared=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model'];pc=shared['ds_llm'];qc=shared['generate_llm']
 for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
  if line.strip() and not line.lstrip().startswith('#') and '=' in line:
   k,v=line.removeprefix('export ').split('=',1)
   if k.strip()=='DS_API_KEY':os.environ[k.strip()]=v.strip().strip('\"\'')
 pbody=component_generation_body(pc.get('extra_body'),'planner');qbody=component_generation_body(qc.get('extra_body'),'QA')
 if pc['chat_model']!='deepseek-flash' or qc['chat_model']!=MODEL:raise ValueError('Configured model mismatch')
 if not pbody['enable_thinking'] or qbody['enable_thinking']:raise ValueError('Expected configured planner thinking on/QA off')
 if not os.environ.get('DS_API_KEY'):raise ValueError('Planner key missing')
 paths=resolve_paths(a.dataset);legacy=OWNER/a.dataset;folder=OWNER/'feedback-v2'/a.dataset;canonical=load_runtime_items(paths['queries'],1000)
 qa_budget=int(qc['max_tokens'])
 if qa_budget<1:raise ValueError('Invalid configured QA output budget')
 def result_path(condition,qid):
  current=folder/condition/'items'/f'{qid}.json'
  if current.exists():return current
  return legacy/condition/'items'/f'{qid}.json'
 cfg=parse_sealed_index_config(paths,a.dataset,folder/'index-llm-cache');cfg.qa_top_k=15;cfg.qa_dense_top_k=5;cfg.qa_dense_candidate_top_k=30
 cfg.reranker_base_url='http://127.0.0.1:12002/v1';cfg.reranker_model_name='bge-reranker-v2-m3';cfg.qa_tokenizer_url='http://127.0.0.1:12030/tokenize';cfg.llm_extra_body=qbody
 native_root=ROOT/'experiment/experiment_results/unified-qa-full-01'/a.dataset/'native-top20';ncp=load(native_root/'contract.json')
 dense_root=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full/dcd-all'/a.dataset;dcp=load(dense_root/'run-contract.json')
 identity=index_fingerprint(paths)
 if ncp['index_fingerprint']!=identity or dcp['index_fingerprint']!=identity or ncp['runtime_sha256']!=sha(paths['queries']):raise ValueError('Frozen source/index mismatch')
 cp={'candidate':'ABL02-dsrr-only','dataset':a.dataset,'conditions':list(CONDITIONS),'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
     'sources':{str(p.relative_to(ROOT)):sha(p) for p in [*Path(__file__).parent.glob('*.py'),ROOT/'src/hipporag/dsrr.py',ROOT/'src/hipporag/qa_rescue_adapter.py',ROOT/'src/hipporag/qa_rescue.py',ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/question_planner.py',ROOT/'src/hipporag/thinking_config.py']},
     'index_fingerprint':identity,'runtime_sha256':sha(paths['queries']),'canonical_ids_sha256':digest([r['id'] for r in canonical]),
     'native_source_contract':sha(native_root/'contract.json'),'dense_source_contract':sha(dense_root/'run-contract.json'),
     'planner_model':pc['chat_model'],'planner_url':pc['api_base'],'planner_body':pbody,'planner_budget':int(pc.get('max_tokens',10000)),
     'qa_model':MODEL,'qa_url':qc['api_base'],'qa_body':qbody,'sef_checkpoint':str(CHECKPOINT),'sef_weights_sha256':sha(CHECKPOINT/'model.safetensors'),
     'initial_on':[15,5],'initial_off':[20,0],'rescue_on':[5,5],'rescue_off':[10,0],'sef_threshold':.009,
     'settings':vars(RescueSettings(plan_tokens=int(pc.get('max_tokens',10000)),answer_tokens=qa_budget,seed_tokens=qa_budget)),
     'planner_policy':'one external decompose per original question; no review/repair/retry; global cap3000','runtime_gold_access':'none','size':1000}
 fp=digest(cp)
 execution_contract=cp
 patch_auth=load(OWNER/'FORMAT_REPAIR_AUTHORIZATION.json')
 if not patch_auth.get('approved') or patch_auth['new_engine_sha256']!=sha(ROOT/'src/hipporag/dsrr.py'):
  raise ValueError('Format patch source identity is not authorized')
 oldcontract=load(legacy/'contract.json')
 ignored={'source_commit','sources','settings'}
 oldsettings=oldcontract['settings'];newsettings=cp['settings']
 if {k:v for k,v in oldsettings.items() if k not in ('answer_tokens','seed_tokens')}!={k:v for k,v in newsettings.items() if k not in ('answer_tokens','seed_tokens')}:raise ValueError('Non-output settings changed')
 if oldsettings['answer_tokens']!=1200 or oldsettings['seed_tokens']!=1200:raise ValueError('Unexpected legacy budget')
 if {k:v for k,v in oldcontract.items() if k not in ignored}!={k:v for k,v in cp.items() if k not in ignored}:raise ValueError('Result-defining settings changed')
 for rel,h in oldcontract['sources'].items():
  if sha(ROOT/rel)==h:continue
  if rel!='src/hipporag/dsrr.py':raise ValueError('Original source changed beyond authorized format patch: '+rel)
  oldsource=subprocess.check_output(['git','show',oldcontract['source_commit']+':'+rel],cwd=ROOT,text=True)
  if hashlib.sha256(oldsource.encode()).hexdigest()!=h:raise ValueError('Original engine hash mismatch')
  oldast=__import__('ast').parse(oldsource);newast=__import__('ast').parse((ROOT/rel).read_text())
  # All non-answer protocol and retrieval functions remain byte-identical.
  unchanged=['merge_passages','seed_key','object_schema','select_initial','RescueSettings']
  for name in unchanged:
   oldnode=next(n for n in oldast.body if getattr(n,'name',None)==name)
   newnode=next(n for n in newast.body if getattr(n,'name',None)==name)
   if __import__('ast').dump(oldnode)!=__import__('ast').dump(newnode):raise ValueError('Unreviewed change: '+name)
 legacy_fp=digest(oldcontract);fp=digest(cp)
 if (folder/'contract.json').exists():
  stored=load(folder/'contract.json')
  semantic=lambda contract:{k:v for k,v in contract.items() if k not in ('source_commit','sources')}
  if semantic(stored)!=semantic(cp):raise ValueError('Version result settings changed')
  migration=load(OWNER/'NETWORK_ISOLATION_AUTHORIZATION.json')
  if not migration.get('approved') or migration['runner_sha256']!=sha(Path(__file__)) or migration['engine_sha256']!=sha(ROOT/'src/hipporag/dsrr.py'):
   raise ValueError('Operational migration source not authorized')
  atomic(folder/'operational-migrations'/f'{digest(execution_contract)}.json',{'at':now(),'execution_contract':execution_contract,'retained_contract_sha256':digest(stored),'change':'isolate external transport failure, no resend, no generation changes'})
  cp=stored;fp=digest(cp)
 else:atomic(folder/'contract.json',cp)
 atomic(folder/'resume-execution.json',{'at':now(),'execution_contract':execution_contract,'original_contract_sha256':legacy_fp,
      'authorized_patch':'configured output budget; bounded failure labels; isolated per-item model-output errors',
      'legacy_success_policy':'explicit heterogeneous reuse; legacy1200, v2 configured budget; not strict uniform-budget ablation',
      'retain_success_and_external_plan_cache':True})
 with httpx.Client(timeout=15,follow_redirects=False) as c:
  services={}
  for endpoint,model in [(qc['api_base'],MODEL),('http://127.0.0.1:12001/v1','bge-m3'),('http://127.0.0.1:12002/v1','bge-reranker-v2-m3')]:
   response=c.get(endpoint.rstrip('/')+'/models');response.raise_for_status();services[endpoint]=response.json();assert model in [m['id'] for m in response.json()['data']]
  response=c.post(cfg.qa_tokenizer_url,json={'model':MODEL,'messages':[{'role':'user','content':'preflight'}],'add_generation_prompt':True,'chat_template_kwargs':qbody['chat_template_kwargs']});response.raise_for_status();assert type(response.json().get('count'))is int
 atomic(folder/'preflight.json',{'at':now(),'services':services,'memory':subprocess.check_output(['free','-h'],text=True),'workers':a.workers,'index_instances':1,'auth_sha256':sha(OWNER/'AUTHORIZATION.json'),'source_fingerprint':fp})
 if a.preflight_only:print('PREFLIGHT PASS',a.dataset,flush=True);return
 settings=RescueSettings(plan_tokens=int(pc.get('max_tokens',10000)),answer_tokens=qa_budget,seed_tokens=qa_budget)
 progress_lock=threading.Lock();active=0;peak=0
 consecutive_bad_batches=0
 with HippoRAG(global_config=cfg) as rag:
  # Immutable index is opened by original producer identity; runtime uses current QA model.
  if not rag.ready_to_retrieve:rag.prepare_retrieval_objects()
  from hipporag.llm.openai_gpt import CacheOpenAI
  runtime_cfg=BaseConfig(llm_name=MODEL,llm_base_url=qc['api_base'],temperature=0,max_new_tokens=qa_budget,max_retry_attempts=0,llm_extra_body=qbody,llm_cache_dir=str(folder/'recognition-cache'))
  runtime_llm=CacheOpenAI.from_experiment_config(runtime_cfg)
  rag.qa_llm=runtime_llm;rag.extraction_llm=runtime_llm
  if rag.rerank_filter is not None:rag.rerank_filter.llm_infer_fn=runtime_llm.infer
  cfg.llm_name=MODEL
  def one(item,condition):
   nonlocal active,peak
   dcd,sef,dsrr=bits(condition);qid=item['id'];q=item['question'];target=folder/condition/'items'/f'{qid}.json'
   prior=result_path(condition,qid)
   if prior.exists():
    old=load(prior)
    expected=fp if prior==target else legacy_fp
    if old.get('status')=='success' and old.get('fingerprint')==expected and old.get('query_id')==qid:
     # Previous success could not have traversed the former raising format branch.
     return
    raise ProtocolError(f'Non-success old item requires audit: {target}')
   with progress_lock:active+=1;peak=max(peak,active)
   adapter=HippoRescueAdapter(rag);client=httpx.Client(timeout=240,follow_redirects=False)
   planner_client=None
   try:
    # Source rows may contain historic answers: project runtime reads ONLY candidate fields.
    nr=load(native_root/'items'/f'{qid}.json');dr=load(dense_root/'results'/f'{qid}.json')
    if nr['query_id']!=qid or nr['question']!=q or nr['fingerprint']!=digest(ncp) or dr['query_id']!=qid or dr['question']!=q:raise ProtocolError('Candidate source identity mismatch')
    keys=nr['pool'];dense_keys=dr['dense_rerank_top10_passage_keys'][:5]
    if len(keys)!=20 or len(set(keys))!=20 or len(dense_keys)!=5 or not set(dense_keys)<=set(dr['dense_candidate_top30_passage_keys']):raise ProtocolError('Invalid frozen candidate branches')
    def passage(k,branch,rank):return Passage(k,rag.chunk_embedding_store.get_row(k)['content'],[{'branch':branch,'rank':rank,'round':0,'query':q}])
    native=[passage(k,'native',j+1) for j,k in enumerate(keys)];dense=[passage(k,'dense',j+1) for j,k in enumerate(dense_keys)]
    sefstatus=None
    def score(p):
     nonlocal sefstatus
     if sefstatus is None:
      r=client.get('http://127.0.0.1:12003/status');r.raise_for_status();sefstatus=r.json()
      if sefstatus.get('checkpoint')!=str(CHECKPOINT) or sefstatus.get('model_type')!='modernbert' or sefstatus.get('max_length')!=2048:raise ProtocolError('SEF identity mismatch')
     payload={'candidate_id':qid+':'+p.id,'input_text':f'<question>{q}</question><context>{p.text}</context>','timeout_seconds':120}
     obj=post_cached(folder/'sef-requests'/qid/f'{p.id}.json','http://127.0.0.1:12003/score',payload,client)
     if obj.get('candidate_id')!=payload['candidate_id'] or obj.get('model_checkpoint')!=str(CHECKPOINT):raise ProtocolError('SEF response mismatch')
     return obj['probability']
    initial,selection=initial_for(native,dense,dcd,sef,score)
    assert not set(selection['scored_ids'])&set(dense_keys if dcd else [])
    # ABL01 planner global per dataset+query, shared by all four on arms.
    def plan(messages,schema,budget):
     nonlocal planner_client
     path=OWNER/'global-plans'/a.dataset/f'{qid}.json'
     request={'messages':messages,'schema':schema,'budget':budget,'model':pc['chat_model'],'endpoint':pc['api_base'],'extra_body':pbody}
     with filelock(OWNER/'locks/planner-budget.lock'):
      if path.exists():
       saved=load(path)
       if saved.get('request')!=request:raise ProtocolError('Global plan request mismatch')
       if saved.get('status')!='responded':raise PlannerUnavailable('Plan already sent but incomplete; never resend')
       return saved['raw'],{**saved['metadata'],'global_plan_reuse':True}
      # Raw unreviewed decompose cache only; never use revised final plan.
      reused=None
      for oldowner in ('DSRR03-think-r3','DSRR03-think-r2','DSRR03-think-r1','DSRR03-think'):
       pth=ROOT/'experiment/experiment_results/diagnosis'/oldowner/a.dataset/'planner-calls'/qid/'decompose.json'
       if not pth.exists():continue
       saved=load(pth);prior=saved.get('request',{});meta=saved.get('metadata',{})
       if saved.get('status')!='responded' or meta.get('finish_reason')!='stop':continue
       if prior.get('messages')!=messages or prior.get('schema')!=schema or prior.get('budget')!=budget:continue
       if meta.get('requested_model')!=pc['chat_model'] or meta.get('endpoint')!=pc['api_base'] or meta.get('effective_thinking')!=pbody['enable_thinking']:continue
       reused=(pth,saved);break
      if reused:
       pth,saved=reused;atomic(path,{'status':'responded','request':request,'raw':saved['raw'],'metadata':saved['metadata'],'reused_from':str(pth),'source_sha256':sha(pth)})
       return saved['raw'],{**saved['metadata'],'global_plan_reuse':True}
      ledgers=list((OWNER/'external-call-ledger').glob('*.json'))
      if len(ledgers)>=3000:raise ProtocolError('Global external3000 budget exhausted')
      reservation=OWNER/'external-call-ledger'/f'{a.dataset}-{qid}.json'
      if reservation.exists():raise PlannerUnavailable('External call already reserved; no retry')
      atomic(reservation,{'status':'started','dataset':a.dataset,'query_id':qid,'request_sha256':digest(request),'at':now()})
      atomic(path,{'status':'started','request':request,'at':now()})
     if planner_client is None:planner_client=QuestionPlanner(pc['chat_model'],pc['api_base'],'DS_API_KEY',timeout=float(pc.get('timeout',120)),extra_body=pbody)
     try:
      raw,meta=planner_client(messages,schema,budget)
     except (httpx.TransportError,httpx.HTTPStatusError) as error:
      # A sent request may have been billed. Preserve it and its reservation.
      atomic(path,{'status':'uncertain','request':request,'error':repr(error),'at':now(),'automatic_retry':False})
      atomic(reservation,{'status':'uncertain','dataset':a.dataset,'query_id':qid,'request_sha256':digest(request),'error':repr(error),'at':now(),'counts_against_cap':True})
      raise PlannerUnavailable(repr(error)) from error
     atomic(path,{'status':'responded','request':request,'raw':raw,'metadata':meta,'at':now()})
     atomic(reservation,{'status':'responded','dataset':a.dataset,'query_id':qid,'request_sha256':digest(request),'metadata':meta,'at':now()})
     return raw,meta
    def llm(messages,schema,budget):
     req={'model':MODEL,'messages':messages,'schema':schema,'budget':budget,'body':qbody};h=digest(req)
     return generation(client,qc['api_base'].rstrip('/'),MODEL,qbody,messages,schema,budget,folder/'qa-requests'/qid/f'{h}.json')
    def retrieve(seed,round_number):
     h=digest({'seed':seed,'round':round_number,'dcd':dcd});path=folder/'rescue-requests'/qid/f'{h}.json'
     if path.exists():
      saved=load(path)
      if saved['status']!='success':raise ProtocolError('Uncertain rescue request')
      return [Passage(**p) for p in saved['passages']]
     atomic(path,{'status':'started','seed':seed,'round':round_number,'dcd':dcd,'sef_enabled':False})
     n,d=adapter.branches(seed,5 if dcd else 10,5 if dcd else 0,round_number)
     extra=merge_passages(n,d)
     atomic(path,{'status':'success','seed':seed,'round':round_number,'dcd':dcd,'sef_enabled':False,'passages':[vars(p) for p in extra]})
     return extra
    events=[]
    def emit(e):events.append(e);atomic(folder/condition/'traces'/f'{qid}.json',{'fingerprint':fp,'events':events})
    if dsrr:
     result=DSRR(llm,retrieve,adapter.token_count,settings,emit,planner=plan).run(q,initial)
    else:
     data={'original_question':q,'current_question':q,'completed_qa':[],'context_all':[{'passage_id':p.id,'text':p.text} for p in initial]}
     system='Answer the question from supplied context. Return JSON only, no reasoning. answer is ONLY the minimal name, place, date, numeral or Yes/No, at most 40 words. Cite supporting passage IDs. If insufficient evidence, answerable=false, answer=null, evidence_ids=[].'
     schema=object_schema({'answerable':{'type':'boolean'},'answer':{'anyOf':[{'type':'string'},{'type':'null'}]},'evidence_ids':{'type':'array','items':{'type':'string','enum':[p.id for p in initial]}}})
     messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}]
     count=adapter.token_count(messages)
     if count>settings.input_tokens or count+settings.answer_tokens>settings.context_window:raise ProtocolError('Single QA context budget exceeded')
     raw,meta=llm(messages,schema,settings.answer_tokens)
     if meta['finish_reason']!='stop':raise ProtocolError('Single QA incomplete')
     obj=json.loads(raw)
     if type(obj.get('answerable'))is not bool or not isinstance(obj.get('evidence_ids'),list) or not set(obj['evidence_ids'])<={p.id for p in initial}:raise ProtocolError('Single QA invalid schema/IDs')
     value=obj['answer'] if obj['answerable'] else 'Unknown'
     if not isinstance(value,str) or not value.strip() or len(value.split())>40:raise ProtocolError('Single QA nonconcise')
     result={'answer':value.strip(),'context':initial,'history':[],'events':[],'calls':[{'component':'single_qa','metadata':meta}],'rescue_rounds':0,'completed_sequential':False,'fallback':False}
    failure_path=folder/condition/'failures'/f'{qid}.json'
    if failure_path.exists():
     history=folder/condition/'failure-history'/f'{qid}.json'
     if not history.exists():atomic(history,load(failure_path))
     failure_path.unlink()
    atomic(target,{'status':'success','execution_revision':'feedback-v2','output_budget':qa_budget,'fingerprint':fp,'query_id':qid,'question':q,'condition':condition,'initial_selection':selection,'initial_context':[vars(p) for p in initial],
                   'result':{**result,'context':[vars(p) for p in result['context']]},'runtime_gold_access':'none'})
    print('success',a.dataset,condition,qid,'answer',result['answer'],'rounds',result['rescue_rounds'],flush=True)
   except Exception as e:
    atomic(folder/condition/'failures'/f'{qid}.json',{'status':'failed','fingerprint':fp,'query_id':qid,'error':repr(e),'at':now()})
    if isolated_item_failure(e):
     print('ITEM_FAILED',a.dataset,condition,qid,repr(e),flush=True)
     return
    raise
   finally:
    if planner_client is not None:planner_client.close()
    client.close();adapter.close()
    with progress_lock:active-=1
  try:
   for condition in CONDITIONS:
    if bits(condition)[1]:ensure_sef(OWNER,CHECKPOINT)
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
     for offset in range(0,1000,a.workers):
      batch=canonical[offset:offset+a.workers]
      list(ex.map(lambda item:one(item,condition),batch))
      bad=sum(not result_path(condition,item['id']).exists() for item in batch)
      consecutive_bad_batches=consecutive_bad_batches+1 if bad==len(batch) else 0
      if consecutive_bad_batches>=2:raise ProtocolError('Systemic output failures: two full failed batches; stop for repair')
    score_condition(folder,condition,canonical,fp,a.dataset,result_path,legacy_fp)
  except Exception as e:
   atomic(folder/'interrupted.json',{'status':'protocol_failure','error':repr(e),'at':now(),'peak_concurrency':peak});raise
  finally:runtime_llm.close()
 print('DATASET_COMPLETE',a.dataset,'conditions4','peak_concurrency',peak,flush=True)

def score_condition(folder,condition,canonical,fp,ds,result_path,legacy_fp):
 # Gold read ONLY after this complete condition has finished generation.
 from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
 answers={};gold={}
 for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.jsonl').read_text().splitlines():
  r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
 for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines():
  r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
 requested_ids=[r['id'] for r in canonical];ids=[];rows=[];failed_ids=[];reused=0
 for i in requested_ids:
  path=result_path(condition,i)
  if path.exists():
   r=load(path)
   assert r['status']=='success' and r['fingerprint'] in (fp,legacy_fp) and r['query_id']==i
   ids.append(i);rows.append(r);reused+=int(r['fingerprint']==legacy_fp)
  else:
   assert (folder/condition/'failures'/f'{i}.json').exists(), 'Missing unaccounted item '+i
   failed_ids.append(i)
 if not rows:raise ValueError('No successful rows; systemic output failure')
 em=QAExactMatch().calculate_metric_scores([answers[i] for i in ids],[r['result']['answer'] for r in rows])[1]
 f1=QAF1Score().calculate_metric_scores([answers[i] for i in ids],[r['result']['answer'] for r in rows])[1];per=[]
 for i,r,e,f in zip(ids,rows,em,f1):
  g=gold[i];keys=[p['id'] for p in r['result']['context']];initial={p['id'] for p in r['initial_context']}
  x={'id':i,'em':e['ExactMatch'],'f1':f['F1'],'er':len(set(keys)&g)/len(g),'fcr':int(g<=set(keys)),'initial_er':len(initial&g)/len(g),'initial_fcr':int(g<=initial)}
  for n in (1,2,5):x[f'recall_at_{n}']=len(set(keys[:n])&g)/len(g)
  x['coverage_at_5']=x['recall_at_5'];x['full_support_at_5']=int(g<=set(keys[:5]));per.append(x)
 summary={'at':now(),'dataset':ds,'condition':condition,'requested':1000,'completed':len(rows),'failed':len(failed_ids),'failed_ids':failed_ids,'reused_legacy1200':reused,'new_configured_budget':len(rows)-reused,'budget_provenance':'legacy1200 and feedback-v2 configured budget; heterogeneous authorized continuation','metric_denominator':1000,'failed_answer_policy':'zero EM/F1; evidence metrics zero as conservative lower bounds; missing context not observed','duplicates':0,'runtime_gold_access':'none','contract_sha256':fp,
          **{k:sum(x[k] for x in per)/1000 for k in per[0] if k!='id'},'per_item':per,'selection':'hold_descriptive_full',
          'successful_items_resource_denominator':len(rows),'avg_k':sum(len(r['result']['context']) for r in rows)/len(rows),'avg_context_characters':sum(sum(len(p['text']) for p in r['result']['context']) for r in rows)/len(rows),
          'rescue_rounds':sum(r['result']['rescue_rounds'] for r in rows),'fallback_count':sum(r['result']['fallback'] for r in rows),
          'effective_calls_usage':{k:sum(c['metadata'].get(k,0) for r in rows for c in r['result']['calls']) for k in ('prompt_tokens','completion_tokens','total_tokens')},
          'cost_scope':'successful item traces only; failed request raw usage retained separately, not total experiment cost',
          'protocol_status':'completed_with_failures' if failed_ids else 'completed',
          'reuse_scope':'169 legacy successful items may be retained without rerun; prompts/budgets differ, no strict paired quality claim'}
 dest=folder/condition/'summary-1000.json';atomic(dest,summary);atomic(folder/condition/'closed.json',{'status':'closed','ids_sha256':digest(ids),'summary_sha256':sha(dest),'completed':len(rows),'failed':len(failed_ids)})
 with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as f:f.write(f'\n- {now()} ABL02-dsrr-only {ds}/{condition} full {len(rows)}/1000 completed, {len(failed_ids)} failed; `{dest}`; legacy1200 reused={reused}; configured-budget continuation; denominator1000; failures-zero conservative evidence lower bounds; contract{fp}; human_authorized_gate_skip; EM/F1/ER/FCR/Recall1,2,5/coverage/full5/K/calls/token/context; runtime Gold none; descriptive hold.\n')
 print('CONDITION_COMPLETE',ds,condition,{k:summary[k] for k in ('em','f1','er','fcr','avg_k')},flush=True)
if __name__=='__main__':main()
