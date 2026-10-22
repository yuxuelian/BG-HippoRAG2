"""Source-backed runner. Never builds indexes; requires explicit frozen site manifest.
The site factory owns existing endpoint clients and sealed-index loading only.
"""
import argparse,concurrent.futures,hashlib,importlib,json,time,subprocess
from pathlib import Path
from common import ROOT,SHARED,OUTPUT,ARMS,atomic
import os
ARMS={**ARMS,'egr-no-retrieval':dict(ARMS['egr']),'full-chain':dict(ARMS['egr']), 'native10':dict(ARMS['native5']), 'native-matched':dict(ARMS['native5'])}

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def readrows(p):
 rows=[json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]
 assert all(set(r)=={'id','question'} and isinstance(r['question'],str) for r in rows)
 assert len({r['id'] for r in rows})==len(rows);return rows

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--manifest',type=Path,required=True);ap.add_argument('--arm',choices=list(ARMS),required=True);ap.add_argument('--stage',choices=['smoke-1','smoke-100','full'],required=True);ap.add_argument('--run-id',required=True);ap.add_argument('--approval',type=Path);ap.add_argument('--direct-full',action='store_true',help='Requires explicit user-approved fresh-full contract; no smoke reuse');a=ap.parse_args()
 cfg=json.loads(a.manifest.read_text());required=['dataset','runtime','factory','index_manifest','source_commit','model_identity','prompt_hash','config_hash','comparability_key','baseline_snapshot','call_bound','endpoint'];assert all(k in cfg for k in required)
 assert cfg['dataset'] in ('hotpotqa','two_wiki','musique')
 assert (ROOT/'src/hipporag/egr_adapter.py').exists(),'Use the Dense/EGR source worktree, not the historical source checkout'
 if cfg.get('experiment')=='ablation':assert cfg['dataset']=='hotpotqa'
 from urllib.parse import urlparse
 assert urlparse(cfg['endpoint']).hostname in ('127.0.0.1','localhost','::1'),'non-loopback requires separately approved bounded runner'
 current=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
 src_tree=subprocess.check_output(['git','rev-parse','HEAD:src'],cwd=ROOT,text=True).strip()
 # Source content identity is the src tree; experiment-script commits must not invalidate a frozen arm.
 if 'src_tree' in cfg: assert src_tree==cfg['src_tree'],'src tree changed'
 else: assert current==cfg['source_commit']
 assert sha(cfg['index_manifest'])==cfg['index_manifest_sha256']
 rows=readrows(cfg['runtime']);assert len(rows)>=100
 run=OUTPUT/a.run_id/cfg['dataset']/a.arm/a.stage;run.resolve().relative_to(OUTPUT.resolve());run.mkdir(parents=True,exist_ok=True)
 previous_path=run/'run-manifest.json'
 previous=json.loads(previous_path.read_text()) if previous_path.exists() else None
 if previous:
  assert previous['runtime_sha256']==sha(cfg['runtime']) and previous['comparability_key']==cfg['comparability_key'], 'resume input/config mismatch'
  history=run/'manifest-history';history.mkdir(exist_ok=True)
  prior_hash=sha(previous_path)
  atomic(history/(prior_hash+'.json'),previous)
 n={'smoke-1':1,'smoke-100':100,'full':len(rows)}[a.stage];selected=rows[:n]
 manifest={**cfg,'runtime_sha256':sha(cfg['runtime']),'ordered_ids':[r['id'] for r in rows],'stage':a.stage,'arm':a.arm,'switches':ARMS[a.arm],'workers':10,'requested':n,'gold_exposed_to_models':False,'status':'running'}
 approval=None
 if a.direct_full:
  assert a.stage=='full' and a.approval
  approval=json.loads(a.approval.read_text())
  assert approval.get('approved') is True and approval.get('protocol')=='fresh-direct-full-v1'
  assert approval.get('dataset')==cfg['dataset'] and approval.get('count')==len(rows)==1000
  assert a.arm in approval['arms'] and approval['runtime_sha256']==sha(cfg['runtime'])
  assert approval['index_manifest_sha256']==cfg['index_manifest_sha256']
  manifest.update(protocol='fresh-direct-full-v1',approval_sha256=sha(a.approval),historical_reused=0)
 if a.stage!='smoke-1' and not a.direct_full:
  startup=run.parent/'smoke-1/run-manifest.json';previous=json.loads(startup.read_text());assert previous['status']=='complete' and previous['runtime_sha256']==manifest['runtime_sha256']
 if a.stage=='full' and not a.direct_full:
  assert a.approval;approval=json.loads(a.approval.read_text());audit=run.parent/'smoke-100/run-manifest.json';prior=json.loads(audit.read_text())
  assert approval['approved'] is True and approval['audit_sha256']==sha(audit) and approval['arm']==a.arm and prior['status']=='complete'
  assert all(prior[k]==manifest[k] for k in ['source_commit','prompt_hash','config_hash','arm'])
  # Full has a different runtime file/hash, but must retain the audited prefix.
  if manifest['ordered_ids'][:100]!=prior['ordered_ids'][:100]:raise ValueError('full runtime does not preserve smoke-100 prefix')
 # Factory must verify sealed index readonly, actual /models identities, use one RAG instance,
 # and return QA object plus preflight evidence. No arbitrary config is inferred here.
 module,func=cfg['factory'].split(':');factory=getattr(importlib.import_module(module),func)
 rag,evidence=factory(cfg=cfg,switches=ARMS[a.arm],output_root=str(run))
 assert evidence['index_readonly'] and evidence['model_verified'] and evidence['single_index']
 assert rag.global_config.qa_top_k==5
 from budget import BudgetedLLM
 guard=BudgetedLLM(rag.qa_llm,cfg['call_bound']);rag.qa_llm=guard
 # Guard native fact-filter inference separately if exposed by this backend.
 retrieval_guard=None
 if getattr(rag,'rerank_filter',None) is not None:
  retrieval_guard=BudgetedLLM(rag.extraction_llm,cfg['retrieval_call_bound'])
  rag.rerank_filter.llm_infer_fn=retrieval_guard.infer
 if cfg.get('require_baseline_before_runtime',False) and (a.stage=='smoke-100' or a.direct_full) and a.arm!='native5':
  snapshot=json.loads(Path(cfg['baseline_snapshot']).read_text())
  # Comparability is semantic: dataset, questions, index bytes, model, prompt.
  # Absolute mount paths are operational and may differ after relocating shared inputs.
  assert snapshot.get('runtime_sha256')==sha(cfg['runtime']), 'baseline incompatible: runtime_sha256'
  for key in ('dataset','index_manifest_sha256','model_identity','prompt_hash','endpoint'):
   assert snapshot.get(key)==cfg.get(key), 'baseline incompatible: '+key
  assert snapshot['status']=='complete'
  assert snapshot.get('switches')==ARMS['native5']
 assert all(getattr(rag.global_config,k)==v for k,v in ARMS[a.arm].items())
 meter=None
 if os.environ.get('DEGR_INSTRUMENT')=='1':
  from instrument import Meter
  meter=Meter().patch(rag)
 manifest['preflight']=evidence;manifest['instrumented']=meter is not None;atomic(run/'run-manifest.json',manifest)
 from controls import egr_control
 control=egr_control(disable_gate=a.arm=='full-chain',no_retrieval=a.arm=='egr-no-retrieval',bridge_top_k=cfg.get('bridge_top_k',3),budget_offset=cfg.get('budget_offset',2));control.__enter__()
 if a.stage=='full' and not a.direct_full:
  import shutil
  for row in rows[:100]:
   name=hashlib.sha256(str(row['id']).encode()).hexdigest()+'.json';src=run.parent/'smoke-100/items'/name;dst=run/'items'/name;dst.parent.mkdir(exist_ok=True);shutil.copy2(src,dst);assert sha(src)==sha(dst)
 from native_cache import load as load_native_cache,decode as decode_native_cache,encode as encode_native_cache
 from shared_cache import SharedRows
 native_cache=load_native_cache(cfg)
 cache_store=SharedRows(cfg['native_cache_source'])
 contract=hashlib.sha256(json.dumps({'config':cfg['comparability_key'],'arm':a.arm,'runtime':manifest['runtime_sha256']},sort_keys=True).encode()).hexdigest()
 def one(row):
  if hasattr(rag.global_config.egr_subqueries,'bind_id'):rag.global_config.egr_subqueries.bind_id(row['id'])
  from hipporag.utils.misc_utils import compute_mdhash_id
  t=time.monotonic();sol=decode_native_cache(native_cache.get(row['id']),cfg,row,20);cache_hit=sol is not None
  if sol is None:
   sol=rag.retrieve([row['question']],num_to_retrieve=20)[0]
   encoded=encode_native_cache(sol,cfg,row['id']);cache_store.update(row['id'],native_top20_cache=encoded)
   native_cache[row['id']]=encoded
  if a.arm in ('native10','native-matched'):
   k=10
   if a.arm=='native-matched':
    dcs=OUTPUT/cfg['dense_run_id']/cfg['dataset']/'dense/full/items'/(hashlib.sha256(str(row['id']).encode()).hexdigest()+'.json')
    prior=json.loads(dcs.read_text());assert prior['id']==row['id']
    k=len(prior['initial_context_ids'])
   initial=list(sol.docs[:k])
  else:initial=rag._get_qa_passages(sol) if ARMS[a.arm]['dense_enabled'] else list(sol.docs[:5])
  initial_ids=[compute_mdhash_id(p,prefix='chunk-') for p in initial]
  if a.arm in ('native10','native-matched'):
   from hipporag.utils.misc_utils import QuerySolution
   answers,raw,meta=rag._native_qa([QuerySolution(question=row['question'],docs=initial)])
  else:answers,raw,meta=rag.qa([sol])
  answer=answers[0]
  record={'id':row['id'],'question':row['question'],'answer':answer.answer,'native_cache_hit':cache_hit,'final_k':len(answer.docs) if ARMS[a.arm]['egr_enabled'] else len(initial),'cost':meter.report() if meter else None,'initial_context_ids':initial_ids,'context_ids':[compute_mdhash_id(p,prefix='chunk-') for p in (answer.docs if ARMS[a.arm]['egr_enabled'] and meta[0].get('egr_chain_called') else initial)],'raw':raw[0],'metadata':meta[0],'trace':answer.qa_trace,'elapsed_seconds':time.monotonic()-t,'arm':a.arm,'gold_exposed_to_models':False}
  plan_events=getattr(getattr(rag.global_config.egr_subqueries,'local',None),'events',{})
  record.update(status='success',contract=contract,decomposition=plan_events)
  name=hashlib.sha256(str(row['id']).encode()).hexdigest()+'.json';atomic(run/'items'/name,record)
 def attempt(row):
  try:
   item=run/'items'/(hashlib.sha256(str(row['id']).encode()).hexdigest()+'.json')
   if item.exists():
    prior=json.loads(item.read_text())
    if prior.get('status')=='success' and prior.get('contract')==contract and prior.get('id')==row['id']:return None
   one(row)
   failed=run/'failures'/(hashlib.sha256(str(row['id']).encode()).hexdigest()+'.json')
   if failed.exists():
    atomic(run/'recovered-failures'/failed.name,json.loads(failed.read_text()));failed.unlink()
   return None
  except Exception as e:
   import traceback
   atomic(run/'failures'/(hashlib.sha256(str(row['id']).encode()).hexdigest()+'.json'),{'id':row['id'],'error':type(e).__name__,'message':str(e),'traceback':traceback.format_exc()});return row['id']
 try:
  todo=selected[100:] if a.stage=='full' and not a.direct_full else selected
  with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:failures=[x for x in pool.map(attempt,todo) if x]
  manifest['failed_ids']=failures
  if failures:raise RuntimeError(f'{len(failures)} items failed; inspect failures/')
  if guard.errors or (retrieval_guard and retrieval_guard.errors):raise RuntimeError('inference accounting errors; run cannot pass audit')
  manifest.update(status='complete',completed=n,reused=100 if a.stage=='full' and not a.direct_full else 0)
 except Exception as e:
  manifest.update(status='failed',error=type(e).__name__);raise
 finally:
  if meter:manifest['cost_totals']=meter.report()
  manifest['qa_usage']=guard.report()
  manifest['retrieval_usage']=retrieval_guard.report() if retrieval_guard else {'status':'not_exposed'}
  if previous:
   manifest['resume_prior_manifest_sha256']=prior_hash
   for usage_key in ('qa_usage','retrieval_usage'):
    for field in ('attempted','completed','errors','prompt_tokens','completion_tokens'):
     if field in manifest[usage_key]:manifest[usage_key][field]+=previous.get(usage_key,{}).get(field,0)
  atomic(run/'run-manifest.json',manifest)
  control.__exit__(None,None,None)
  if hasattr(rag,'close'):rag.close()
if __name__=='__main__':main()
