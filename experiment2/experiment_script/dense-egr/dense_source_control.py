"""HotpotQA shared Dense Top30/Rerank5 source control, no EGR or Gold runtime."""
import argparse,concurrent.futures,hashlib,json,time
from pathlib import Path
from common import OUTPUT,atomic
from native_cache import load,decode
from factory import create
from budget import BudgetedLLM

def main():
 p=argparse.ArgumentParser();p.add_argument('--stage',choices=['smoke-1','full'],required=True);p.add_argument('--dataset',choices=['hotpotqa','two_wiki','musique'],default='hotpotqa');a=p.parse_args()
 run='seed42-replication-v1';cfg=json.loads((OUTPUT/'site-manifests'/run/(a.dataset+'.json')).read_text())
 out=OUTPUT/run/('dense-source-control' if a.dataset=='hotpotqa' else 'dense-source-control-'+a.dataset)/a.stage
 rows=[json.loads(l) for l in Path(cfg['runtime']).read_text().splitlines()]
 if a.stage=='full':assert json.loads((out.parent/'smoke-1/manifest.json').read_text())['status']=='complete'
 selected=rows[:1] if a.stage=='smoke-1' else rows
 rag,_=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(out))
 guard=BudgetedLLM(rag.qa_llm,3*len(selected));rag.qa_llm=guard;cache=load(cfg)
 manifest={'status':'running','dataset':a.dataset,'stage':a.stage,'requested':len(selected),'workers':10,'gold_exposed_to_models':False,'authorization':'user smoke1 then full; skip smoke100','max_qa_calls':3*len(selected)};atomic(out/'manifest.json',manifest)
 from hipporag.utils.misc_utils import QuerySolution,compute_mdhash_id
 def one(row):
  dest=out/'items'/(hashlib.sha256(row['id'].encode()).hexdigest()+'.json')
  if dest.exists() and json.loads(dest.read_text()).get('status')=='success':return
  started=time.monotonic();native=decode(cache[row['id']],cfg,row,20)
  ids,_=rag.dense_passage_retrieval(row['question'])
  passages=[rag.chunk_embedding_store.get_row(rag.passage_node_keys[i])['content'] for i in ids[:30]]
  indexes=rag.passage_reranker.rerank(row['question'],passages,5,strict=True)
  dense=[passages[i] for i in indexes];merged=list(dict.fromkeys(list(native.docs[:5])+dense))
  variants={}
  for key,docs in [('dense-rerank5',dense),('dense',merged),('native-matched',list(native.docs[:len(merged)]))]:
   answers,raw,meta=rag._native_qa([QuerySolution(question=row['question'],docs=docs)])
   variants[key]={'answer':answers[0].answer,'context_ids':[compute_mdhash_id(t,prefix='chunk-') for t in docs],'initial_context_ids':[compute_mdhash_id(t,prefix='chunk-') for t in docs],'metadata':meta[0],'raw':raw[0]}
  atomic(dest,{'id':row['id'],'question':row['question'],'status':'success','variants':variants,'elapsed_seconds':time.monotonic()-started,'gold_exposed_to_models':False})
 try:
  with concurrent.futures.ThreadPoolExecutor(10) as pool:list(pool.map(one,selected))
  manifest.update(status='complete',completed=len(selected))
 finally:
  manifest['qa_usage']=guard.report();atomic(out/'manifest.json',manifest);rag.close()
if __name__=='__main__':main()
