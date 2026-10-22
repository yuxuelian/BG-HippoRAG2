"""Repair only incompatible equal-K Native controls; synchronize superseded DCS copies."""
import argparse, concurrent.futures, hashlib, time
from repair_p0_inplace import ROOT,A,read,rows,atomic,hid,digest,sha,VERSION


def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',required=True);p.add_argument('--workers',type=int,default=10);a=p.parse_args();ds=a.dataset;root=A/ds
 assert read(root/'p0-repair-journal.json')['status']=='complete'
 from factory import create
 from budget import BudgetedLLM
 from hipporag.utils.misc_utils import QuerySolution
 inp=read(root/'p0-repair-input.json')['rows'];cfg=read(root/'runs/native5/run-manifest.json')
 rag,_=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(root/'p0-repair-cache'))
 guard=BudgetedLLM(rag.qa_llm,2000);rag.qa_llm=guard
 counts={}
 rows_cache={arm:{i:x for i,(_,x) in rows(A/'native-controls-v2'/ds/'full'/arm/'items').items()} for arm in ['native10','native-matched']}
 try:
  for arm in ['native10','native-matched']:
   rr=rows(A/'native-controls-v2'/ds/'full'/arm/'items')
   pending=[]
   for r in inp:
    s=read(root/'p0-snapshots'/(hashlib.sha256(r['id'].encode()).hexdigest()+'.json'));docs=s['native20'][:10 if arm=='native10' else len(s['dense_docs'])]
    path,x=rr[r['id']];ids=list(map(hid,docs))
    if x.get('initial_context_ids',x['context_ids'])==ids and x['context_ids']==ids:continue
    pending.append((r,docs,path,ids))
   def one(task):
    r,docs,path,ids=task;start=time.monotonic()
    # Reuse any historical/repaired Native control already evaluated on exactly these IDs.
    candidates=[]
    for source_arm in ['native10','native-matched']:
     source=rows_cache[source_arm][r['id']]
     if source['context_ids']==ids:candidates.append(source)
    if candidates:
     old=candidates[0];atomic(path,{**old,'initial_context_ids':ids,'status':'success',
        'p0_repair':{'version':VERSION,'old_sha256':sha(path),'model_calls':0,'source':'matching historical Native control'}})
     return
    ans,raw,meta=rag._native_qa([QuerySolution(question=r['question'],docs=docs)])
    atomic(path,{'id':r['id'],'question':r['question'],'answer':ans[0].answer,'raw':raw[0],'metadata':meta[0],
     'initial_context_ids':ids,'context_ids':ids,'context_k':len(ids),'status':'success','elapsed_seconds':time.monotonic()-start,
     'gold_exposed_to_models':False,'p0_repair':{'version':VERSION,'old_sha256':sha(path),'latency_scope':'incremental QA only'}})
   # Bounded batches keep <=workers submitted jobs, no index duplication.
   with concurrent.futures.ThreadPoolExecutor(a.workers) as pool:
    for i in range(0,len(pending),a.workers):list(pool.map(one,pending[i:i+a.workers]))
   counts[arm]={'repaired':len(pending),'reused':1000-len(pending)};print(ds,arm,counts[arm],flush=True)
  # Earlier partial-prefix repair copies must not remain a divergent manuscript source.
  repaired=A/'native-prefix-repair-v1'/ds
  if repaired.exists():
   for dest_arm,source in [('dcs',root/'runs/dense/items'),('native-matched',A/'native-controls-v2'/ds/'full/native-matched/items')]:
    dst=rows(repaired/dest_arm/'items');src=rows(source)
    for i,(path,old) in dst.items():
     value=src[i][1]
     if old!=value:atomic(path,value)
  atomic(root/'p0-native-controls-audit.json',{'status':'complete','counts':counts,'qa_usage':guard.report(),'version':VERSION})
 finally:
  if hasattr(rag,'close'):rag.close()

if __name__=='__main__':main()
