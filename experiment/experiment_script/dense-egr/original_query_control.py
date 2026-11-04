"""Frozen-EGR-matched original-question replay: Gold-blind preflight and per-item execution.

Replay EGR's actual routed set, retrieval-round count and final context count.
Each round selects the next three unseen results from the frozen Native Top-20
for the original question. This reuses the exact initial-retrieval snapshot;
no new filter/embedding invocation is represented as a new retrieval call.
The final EGR joint solver and verifier are run on the fixed control context.
"""
from __future__ import annotations
import argparse, hashlib, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SEALED=ROOT/'experiment/sealed/full1000-three-datasets-v1'
SHARED=ROOT/'experiment/shared'
OUTPUT=ROOT/'experiment/experiment_results/dense-egr/original-query-matched-v1'
sys.path.insert(0,str(ROOT/'src'))
def atomic(path,payload):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n');os.replace(tmp,path)

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for x in iter(lambda:f.read(1024*1024),b''):h.update(x)
 return h.hexdigest()
def load_items(p):
 result={}
 for f in p.glob('*.json'):
  x=json.loads(f.read_text());assert x['id'] not in result;result[x['id']]=x
 assert len(result)==1000
 return result

def prepare(ds):
 from hipporag.utils.misc_utils import compute_mdhash_id
 raw=SHARED/'00_1000_query'/f'{ds}.jsonl'
 rows=[json.loads(s) for s in raw.read_text().splitlines() if s.strip()]
 assert len(rows)==len({x['id'] for x in rows})==1000
 baseline=load_items(SEALED/ds/'runs/egr/full/items')
 assert set(baseline)=={x['id'] for x in rows}
 inputs=[]
 for row in rows:
  b=baseline[row['id']]; assert b['question']==row['question'] and b['status']=='success' and not b['gold_exposed_to_models']
  cache=row['native_top20_cache']['result']; assert cache['question']==row['question'] and len(cache['docs'])==20
  ids=[compute_mdhash_id(t,prefix='chunk-') for t in cache['docs']]
  assert ids[:5]==b['initial_context_ids']
  meta=b['metadata'];routed=bool(meta.get('egr_chain_called'));events=meta.get('egr',{}).get('events',[])
  n=sum(e.get('kind')=='retrieval' for e in events);assert len(b['context_ids'])==5+3*n
  if n and not routed:raise ValueError('non-routed retrieval')
  plans=row.get('decomposed_questions'); assert isinstance(plans,list) and 1<=len(plans)<=4
  inputs.append({'id':row['id'],'question':row['question'],'docs':cache['docs'][:5+3*n],
   'routed':routed,'rounds':n,'reference_final_k':len(b['context_ids']),
   'baseline_answer':meta.get('native_answer',b['answer']),'plan':plans,'original_item_sha256':digest(SEALED/ds/'runs/egr/full/items'/(hashlib.sha256(str(row['id']).encode()).hexdigest()+'.json'))})
 return inputs

def run(ds,stage,workers):
 import httpx
 from budget import BudgetedLLM
 from factory import create
 from hipporag.egr_chain import EvidenceChainRepairRunner
 from hipporag.egr_verifier import verify_answer
 from hipporag.evidence import Passage,RetrievalExhausted,ContextBudgetExceeded
 from hipporag.utils.misc_utils import compute_mdhash_id
 from hipporag.thinking_config import component_generation_body
 inp=prepare(ds);n={'smoke-1':1,'smoke-100':100,'full':1000}[stage]; rows=inp[:n]
 source=json.loads((SEALED/ds/'runs/egr/full/run-manifest.json').read_text())
 cfg={k:v for k,v in source.items()};target=SHARED/'02_indexs'/ds
 cfg['index_manifest']=str(target/'SEALED.json');cfg['index_root']=str(target/Path(source['index_root']).name)
 cfg['base_config']=dict(source['base_config']);cfg['base_config']['save_dir']=str(target)
 assert digest(cfg['index_manifest'])==cfg['index_manifest_sha256']
 out=OUTPUT/ds/stage; out.mkdir(parents=True,exist_ok=False)
 if stage=='full':
  import shutil
  prefix=OUTPUT/ds/'smoke-100'; old=json.loads((prefix/'run-manifest.json').read_text())
  assert old['status']=='complete' and old['completed']==100 and old['index_sha256']==cfg['index_manifest_sha256']
  assert old['ids_sha256']==hashlib.sha256('\n'.join(r['id'] for r in inp[:100]).encode()).hexdigest()
  (out/'items').mkdir()
  for row in inp[:100]:
   name=hashlib.sha256(row['id'].encode()).hexdigest()+'.json';src=prefix/'items'/name;dst=out/'items'/name
   prior=json.loads(src.read_text());assert prior['id']==row['id'] and prior['status']=='success' and prior['reference_item_sha256']==row['original_item_sha256']
   shutil.copy2(src,dst);assert digest(src)==digest(dst)
 contract={'schema':'original-query-fixed-snapshot-v1','dataset':ds,'stage':stage,'source':'sealed EGR full',
  'index_sha256':cfg['index_manifest_sha256'],'ids_sha256':hashlib.sha256('\n'.join(r['id'] for r in rows).encode()).hexdigest(),
  'workers':workers,'count':n,'gold_exposed_to_models':False,'retrieval':'frozen native top20 snapshot replay',
  'rounds':'exact EGR reference successful retrieval rounds','solver':'single EGR joint solve after fixed retrieval rounds and verifier',
  'qa_call_bound':n*8,'note':'control skips EGR intermediate solve calls; not matched in LLM call count'}
 atomic(out/'run-manifest.json',{**contract,'status':'initializing'})
 # egr_enabled=False avoids dynamic decomposition API and shared-input mutation.
 rag,ev=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(out))
 guard=BudgetedLLM(rag.qa_llm,n*8);rag.qa_llm=guard
 def one(row):
  start=time.monotonic();key=hashlib.sha256(row['id'].encode()).hexdigest();p=out/'items'/f'{key}.json';ids=[compute_mdhash_id(t,prefix='chunk-') for t in row['docs']]
  if not row['routed']:
   answer=row['baseline_answer'];events=[]
  else:
   events=[];config=rag.global_config; context=[Passage(i,t) for i,t in zip(ids,row['docs'],strict=True)]
   def judge(messages):
    with httpx.Client(timeout=240,follow_redirects=False) as client:
     r=client.post(config.qa_tokenizer_url,json={'model':config.llm_name,'messages':messages,'add_generation_prompt':True,'chat_template_kwargs':component_generation_body(config.llm_extra_body,'EGR')['chat_template_kwargs']});r.raise_for_status();num=r.json()['count']
    if num>config.qa_input_token_limit or num+config.egr_answer_tokens>config.qa_context_window:raise ContextBudgetExceeded('input overflow')
    text,meta,hit=guard.infer(messages,temperature=0,max_tokens=config.egr_answer_tokens,extra_body=component_generation_body(config.llm_extra_body,'EGR'))
    return ('TRUNCATED_OUTPUT' if meta.get('finish_reason') not in (None,'stop') else text),meta
   def no_retrieval(*_):raise RetrievalExhausted('fixed matched retrieval rounds already completed')
   result=EvidenceChainRepairRunner(judge,no_retrieval,events.append).run(row['question'],row['plan'],context)
   try:result=verify_answer(row['question'],row['plan'],result,judge,events)
   except ContextBudgetExceeded:events.append({'kind':'verification_context_budget_exceeded'})
   answer=result['answer']
  atomic(p,{'status':'success','id':row['id'],'question':row['question'],'answer':answer,'context_ids':ids,
   'routed':row['routed'],'reference_rounds':row['rounds'],'control_rounds':row['rounds'],
   'reference_final_k':row['reference_final_k'],'events':events,'elapsed_seconds':time.monotonic()-start,
   'gold_exposed_to_models':False,'reference_item_sha256':row['original_item_sha256']})
 try:
  pending=rows[100:] if stage=='full' else rows
  with ThreadPoolExecutor(max_workers=workers) as pool:list(pool.map(one,pending))
  report=guard.report();assert not report['errors']
  atomic(out/'run-manifest.json',{**contract,'status':'complete','completed':n,'qa_usage':report,'preflight':ev,'reused_count':100 if stage=='full' else 0})
 except BaseException as e:
  atomic(out/'run-manifest.json',{**contract,'status':'failed','error':repr(e),'qa_usage':guard.report()});raise
 finally:
  if hasattr(rag,'close'):rag.close()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--dataset',required=True,choices=['hotpotqa','two_wiki','musique']);p.add_argument('--stage',required=True,choices=['preflight','smoke-1','smoke-100','full']);p.add_argument('--workers',type=int,default=10);a=p.parse_args()
 if a.stage=='preflight':
  rows=prepare(a.dataset);print(json.dumps({'dataset':a.dataset,'count':len(rows),'routed':sum(x['routed'] for x in rows),'rounds':sum(x['rounds'] for x in rows),'max_context':max(len(x['docs']) for x in rows)}))
 else:run(a.dataset,a.stage,a.workers)
