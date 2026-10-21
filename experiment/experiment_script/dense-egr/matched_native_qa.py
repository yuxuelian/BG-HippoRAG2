"""Same-snapshot native5/native10/native-matched/DCS QA. No planner, no Gold runtime."""
import argparse,json,hashlib,time,concurrent.futures
from pathlib import Path
from common import OUTPUT,atomic
from native_cache import load,decode,identity

def main():
 p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--stage',choices=['smoke-1','full'],required=True);a=p.parse_args();cfg=json.loads(a.manifest.read_text());ds=cfg['dataset'];root=OUTPUT/'native-matched-v1'/ds;rows=[json.loads(l) for l in Path(cfg['runtime']).read_text().splitlines()];assert len(rows)==1000
 out=root/a.stage;assert not out.exists();snap=root/'snapshots';snap.mkdir(parents=True,exist_ok=True)
 if a.stage=='full':assert json.loads((root/'smoke-1/manifest.json').read_text())['status']=='complete'
 from factory import create
 from budget import BudgetedLLM
 from hipporag.utils.misc_utils import QuerySolution,compute_mdhash_id
 rag,_=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(out));guard=BudgetedLLM(rag.qa_llm,5000);rag.qa_llm=guard;caches=load(cfg)
 selected=rows[:1] if a.stage=='smoke-1' else rows
 def snapshot(row):
  f=snap/(row['id']+'.json')
  if f.exists():
   x=json.loads(f.read_text());assert x['identity']==identity(cfg) and x['question']==row['question'];return x
  sol=decode(caches.get(row['id']),cfg,row,20);assert sol is not None,'requires verified Top20 cache'
  ids,_=rag.dense_passage_retrieval(row['question']);pool=[rag.chunk_embedding_store.get_row(rag.passage_node_keys[i])['content'] for i in ids[:cfg['base_config']['qa_dense_candidate_top_k']]];keep=rag.passage_reranker.rerank(row['question'],pool,cfg['base_config']['qa_dense_top_k'],strict=True);dense=list(dict.fromkeys(sol.docs[:5]+[pool[i] for i in keep]));assert 5<=len(dense)<=10
  x={'id':row['id'],'question':row['question'],'identity':identity(cfg),'native20':sol.docs,'dcs':dense};atomic(f,x);return x
 try:
  with concurrent.futures.ThreadPoolExecutor(10) as pool:list(pool.map(snapshot,selected))
  for arm in ['native5','native10','native-matched','dcs']:
   def one(row):
    x=snapshot(row);k=len(x['dcs']);docs=x['dcs'] if arm=='dcs' else x['native20'][:{'native5':5,'native10':10,'native-matched':k}[arm]]
    started=time.monotonic();answer,raw,meta=rag._native_qa([QuerySolution(question=row['question'],docs=docs)])
    atomic(out/arm/'items'/(row['id']+'.json'),{'id':row['id'],'question':row['question'],'answer':answer[0].answer,'raw':raw[0],'metadata':meta[0],'context_ids':[compute_mdhash_id(t,prefix='chunk-') for t in docs],'context_k':len(docs),'snapshot_sha256':hashlib.sha256((snap/(row['id']+'.json')).read_bytes()).hexdigest(),'elapsed_seconds':time.monotonic()-started,'gold_exposed':False})
   with concurrent.futures.ThreadPoolExecutor(10) as pool:list(pool.map(one,selected))
  assert guard.errors==0;atomic(out/'manifest.json',{'status':'complete','dataset':ds,'count':len(selected),'stage':a.stage,'workers':10,'arms':['native5','native10','native-matched','dcs'],'qa_usage':guard.report(),'cache_identity':identity(cfg),'user_authorization':'smoke-1 then direct full; no smoke100 required','source_commit':__import__('subprocess').check_output(['git','rev-parse','HEAD'],text=True).strip()})
 finally:
  if hasattr(rag,'close'):rag.close()
if __name__=='__main__':main()
