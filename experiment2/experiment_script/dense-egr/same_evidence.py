"""Frozen Top-5 EGR experiment: audit, snapshot, and gated execution.

Uses an existing completed native run as the question-only and passage-ID source.
The snapshot has no reference answers/evidence. Audit compares exact item IDs,
question order, provenance, token use and passage text hashes; no model calls.
Execution uses the native answer from the same baseline item and only invokes
EGR repair for gate-routed questions. It never reruns initial retrieval or QA.
"""
from __future__ import annotations
import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
from urllib.parse import urlparse
from common import OUTPUT,atomic


def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def read(path):return json.loads(Path(path).read_text())
def item_path(root,id):return Path(root)/'items'/(hashlib.sha256(str(id).encode()).hexdigest()+'.json')
def baseline_records(root,runtime):
 manifest=read(Path(root)/'run-manifest.json')
 rows=[json.loads(l) for l in Path(runtime).read_text().splitlines() if l.strip()]
 if len(rows) not in (100,1000) or len({r['id'] for r in rows})!=len(rows):raise ValueError('requires fixed 100 or 1000 unique question-only inputs')
 if any(set(r)!={'id','question'} for r in rows):raise ValueError('runtime fields must be id and question only')
 if manifest.get('status')!='complete' or manifest.get('completed')!=len(rows) or manifest.get('failed_ids'):raise ValueError('baseline incomplete')
 if manifest.get('switches')!={'dense_enabled':False,'egr_enabled':False}:raise ValueError('baseline must be Native')
 if manifest.get('runtime_sha256')!=digest(runtime):raise ValueError('runtime hash mismatch')
 if manifest.get('ordered_ids')!=[r['id'] for r in rows]:raise ValueError('ordered IDs mismatch')
 if not manifest.get('gold_exposed_to_models') is False:raise ValueError('Gold boundary not attested')
 records=[]
 for r in rows:
  p=item_path(root,r['id']);x=read(p)
  if x['id']!=r['id'] or x['question']!=r['question'] or x['arm']!='native5':raise ValueError('item identity mismatch')
  if len(x['initial_context_ids'])!=5 or len(set(x['initial_context_ids']))!=5:raise ValueError('expected five unique initial IDs')
  if x['initial_context_ids']!=x['context_ids']:raise ValueError('native final evidence differs from initial')
  if not isinstance(x['answer'],str) or not x.get('raw'):raise ValueError('missing baseline response')
  meta=x['metadata']
  if not all(isinstance(meta.get(k),int) and meta[k]>=0 for k in ['prompt_tokens','completion_tokens']):raise ValueError('baseline usage unavailable')
  records.append((r,x,p))
 expected={item_path(root,r['id']).name for r in rows}
 if {p.name for p in (Path(root)/'items').glob('*.json')}!=expected:raise ValueError('baseline extra or missing items')
 return manifest,records

def snapshot(args):
 m,records=baseline_records(args.baseline,args.runtime)
 if digest(m['index_manifest'])!=m['index_manifest_sha256']:raise ValueError('sealed manifest drift')
 # Read only the single dataset's passage store; one index per process.
 import pyarrow.parquet as pq
 path=Path(m['index_root'])/'chunk_embeddings/vdb_chunk.parquet'
 table=pq.read_table(path,columns=['hash_id','content']);mapping=dict(zip(table['hash_id'].to_pylist(),table['content'].to_pylist()))
 from hipporag.utils.misc_utils import compute_mdhash_id
 entries=[]
 for row,x,p in records:
  texts=[]
  for id in x['initial_context_ids']:
   text=mapping[id]
   if compute_mdhash_id(text,prefix='chunk-')!=id:raise ValueError('chunk ID/text mismatch')
   texts.append(text)
  entries.append({'id':row['id'],'question':row['question'],'context_ids':x['initial_context_ids'],'contexts':texts,'baseline_item_sha256':digest(p)})
 out=Path(args.output);out.resolve().relative_to(OUTPUT.resolve())
 if out.exists():raise ValueError('snapshot output exists')
 out.mkdir(parents=True)
 (out/'items.jsonl').write_text(''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in entries))
 contract={'schema':'same-evidence-v1','baseline_root':str(Path(args.baseline).resolve()),'baseline_manifest_sha256':digest(Path(args.baseline)/'run-manifest.json'),'runtime_sha256':digest(args.runtime),'ordered_ids_sha256':hashlib.sha256(json.dumps([e['id'] for e in entries],ensure_ascii=False).encode()).hexdigest(),'snapshot_sha256':digest(out/'items.jsonl'),'sealed_sha256':m['index_manifest_sha256'],'model_identity':m['model_identity'],'qa_prompt_contract':m['prompt_hash'],'source_commit':m['source_commit'],'dataset':m['dataset'],'count':len(entries),'baseline_reuse':'conditional on execution compatibility checks','gold_used':False}
 atomic(out/'snapshot-manifest.json',contract);print(json.dumps(contract,ensure_ascii=False,indent=2))

def execute(args):
 snapshot=Path(args.snapshot);contract=read(snapshot/'snapshot-manifest.json')
 if digest(snapshot/'items.jsonl')!=contract['snapshot_sha256']:raise ValueError('snapshot tampered')
 rows=[json.loads(l) for l in (snapshot/'items.jsonl').read_text().splitlines() if l.strip()]
 m,base=baseline_records(contract['baseline_root'],args.runtime)
 if digest(Path(contract['baseline_root'])/'run-manifest.json')!=contract['baseline_manifest_sha256']:raise ValueError('baseline changed')
 if m['index_manifest_sha256']!=contract['sealed_sha256'] or m['model_identity']!=contract['model_identity'] or m['prompt_hash']!=contract['qa_prompt_contract']:raise ValueError('baseline compatibility drift')
 if urlparse(m['endpoint']).hostname not in ('127.0.0.1','localhost','::1'):raise ValueError('non-loopback requires explicit approved adapter')
 for e,(r,x,p) in zip(rows,base,strict=True):
  if e['id']!=r['id'] or digest(p)!=e['baseline_item_sha256'] or e['context_ids']!=x['initial_context_ids']:raise ValueError('baseline/snapshot mismatch')
 stage=args.stage
 if stage=='full':
  approval=read(args.approval)
  if approval.get('protocol')!='fresh-direct-full-v1' or approval.get('approved') is not True or approval.get('runtime_sha256')!=digest(args.runtime) or approval.get('count')!=len(rows):raise ValueError('full authorization mismatch')
 elif stage=='smoke-100' and len(rows)!=100:raise ValueError('smoke100 snapshot must contain100 items')
 selected=rows[:1] if stage=='smoke-1' else rows
 out=Path(args.output);out.resolve().relative_to(OUTPUT.resolve())
 previous=read(out/'manifest.json') if args.resume else None
 if out.exists() and not args.resume:raise ValueError('run output exists')
 if previous:
  if previous['snapshot_sha256']!=contract['snapshot_sha256'] or previous['stage']!=stage:raise ValueError('resume identity mismatch')
 if stage=='smoke-100':
  if not args.startup:raise ValueError('smoke-1 evidence required')
  s=read(Path(args.startup)/'manifest.json')
  if s['status']!='complete' or s['snapshot_sha256']!=contract['snapshot_sha256']:raise ValueError('startup mismatch')
 cfg=read(args.site_manifest)
 if any(cfg.get(k)!=m.get(k) for k in ['dataset','model_identity','index_manifest_sha256','comparability_key','prompt_hash','config_hash']):raise ValueError('site manifest differs from frozen baseline')
 # Source must match baseline evaluated implementation, not merely an unverified label.
 repo=Path(__file__).resolve().parents[3]
 src=subprocess.check_output(['git','rev-parse','HEAD:src'],cwd=repo,text=True).strip()
 old=subprocess.check_output(['git','rev-parse',m['source_commit']+':src'],cwd=repo,text=True).strip()
 if src!=old:raise ValueError('production src differs from baseline; do not reuse without new audit')
 from factory import create
 from budget import BudgetedLLM
 from hipporag.egr_gate import decide
 from hipporag.egr_adapter import run_chain
 from hipporag.utils.misc_utils import QuerySolution
 rag,_=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':True},output_root=str(out))
 guard=BudgetedLLM(rag.qa_llm,args.max_qa_calls);rag.qa_llm=guard
 retrieval=None
 if getattr(rag,'rerank_filter',None) is not None:
  retrieval=BudgetedLLM(rag.extraction_llm,args.max_retrieval_calls);rag.rerank_filter.llm_infer_fn=retrieval.infer
 out.mkdir(parents=True,exist_ok=True)
 run={'schema':'same-evidence-run-v1','stage':stage,'status':'running','snapshot_sha256':contract['snapshot_sha256'],'baseline_manifest_sha256':contract['baseline_manifest_sha256'],'count':len(selected),'qa_call_bound':args.max_qa_calls,'retrieval_call_bound':args.max_retrieval_calls,'dataset':m['dataset'],'gold_used':False,'initial_native_qa':'reused from audited baseline'}
 run['workers']=args.workers
 if previous:run['resume_prior']=previous
 atomic(out/'manifest.json',run)
 def one(pair):
   e,(_,x,p)=pair
   dest=item_path(out,e['id'])
   if dest.exists():
    saved=read(dest)
    if saved['id']!=e['id'] or saved['baseline_item_sha256']!=digest(p):raise ValueError('resume item mismatch')
    return
   if hasattr(rag.global_config.egr_subqueries,'bind_id'):rag.global_config.egr_subqueries.bind_id(e['id'])
   decision=decide(e['question'],x['answer'],e['contexts']);start=time.monotonic()
   if decision.route_to_repair:
    sol=QuerySolution(question=e['question'],docs=list(e['contexts']))
    result,_,meta=run_chain(rag,sol,e['contexts'])
    answer=result.answer;final_ids=[__import__('hipporag.utils.misc_utils',fromlist=['compute_mdhash_id']).compute_mdhash_id(t,prefix='chunk-') for t in result.docs]
   else:answer=x['answer'];final_ids=e['context_ids'];meta={}
   record={'status':'success','id':e['id'],'question':e['question'],'answer':answer,'baseline_answer':x['answer'],'initial_context_ids':e['context_ids'],'context_ids':final_ids,'gate':decision.to_dict(),'routed':decision.route_to_repair,'egr':meta,'baseline_item_sha256':digest(p),'repair_elapsed_seconds':time.monotonic()-start}
   atomic(item_path(out,e['id']),record)
 try:
  from concurrent.futures import ThreadPoolExecutor
  with ThreadPoolExecutor(max_workers=args.workers) as pool:list(pool.map(one,zip(selected,base,strict=False)))
  if guard.errors or (retrieval and retrieval.errors):raise RuntimeError('usage/accounting error')
  run.update(status='complete',completed=len(selected))
 except BaseException as exc:
  run.update(status='failed',error=repr(exc));raise
 finally:
  run['qa_usage']=guard.report();run['retrieval_usage']=retrieval.report() if retrieval else {'status':'not_exposed'}
  if previous:
   for key in ('qa_usage','retrieval_usage'):
    for field in ('attempted','completed','errors','prompt_tokens','completion_tokens'):
     if field in run[key]:run[key][field]+=previous.get(key,{}).get(field,0)
  atomic(out/'manifest.json',run)
  if hasattr(rag,'close'):rag.close()
 print(json.dumps(run,ensure_ascii=False,indent=2))

def main():
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
 a=sub.add_parser('snapshot');a.add_argument('--baseline',required=True,type=Path);a.add_argument('--runtime',required=True,type=Path);a.add_argument('--output',required=True,type=Path);a.set_defaults(fn=snapshot)
 e=sub.add_parser('run');e.add_argument('--snapshot',required=True,type=Path);e.add_argument('--runtime',required=True,type=Path);e.add_argument('--site-manifest',required=True,type=Path);e.add_argument('--output',required=True,type=Path);e.add_argument('--stage',choices=['smoke-1','smoke-100','full'],required=True);e.add_argument('--approval',type=Path);e.add_argument('--resume',action='store_true');e.add_argument('--workers',type=int,default=10);e.add_argument('--startup',type=Path);e.add_argument('--max-qa-calls',type=int,default=1200);e.add_argument('--max-retrieval-calls',type=int,default=1200);e.set_defaults(fn=execute)
 args=p.parse_args();args.fn(args)
if __name__=='__main__':main()
