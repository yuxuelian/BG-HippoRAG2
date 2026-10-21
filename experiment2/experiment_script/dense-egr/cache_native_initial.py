"""Cache original Native retrieval for one dataset; run datasets serially.
Writes only native_top20_cache into the user-authorized enriched shared JSONL.
Does not pass source Gold/decompositions to retrieval. Atomic per-item checkpoints.
"""
import argparse,json,os,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from common import atomic,OUTPUT
from native_cache import encode,decode,identity

def main():
 p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--workers',type=int,default=10);a=p.parse_args()
 cfg=json.loads(a.manifest.read_text());source=Path('experiment2/shared/00_1000_query')/(cfg['dataset']+'.jsonl');before=source.read_bytes();rows=[json.loads(l) for l in before.decode().splitlines() if l.strip()];assert len(rows)==1000
 out=OUTPUT/'native-initial-cache'/cfg['dataset']/identity(cfg);out.mkdir(parents=True,exist_ok=True)
 from factory import create
 rag,_=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(out))
 from budget import BudgetedLLM
 guard=BudgetedLLM(rag.extraction_llm,10000)
 if rag.rerank_filter is not None:rag.rerank_filter.llm_infer_fn=guard.infer
 started=time.monotonic()
 def one(row):
  path=out/'items'/(row['id']+'.json')
  cache=json.loads(path.read_text()) if path.exists() else row.get('native_top20_cache')
  if decode(cache,cfg,{'id':row['id'],'question':row['question']}) is not None:return row['id'],cache
  sol=rag.retrieve([row['question']],num_to_retrieve=20)[0];cache=encode(sol,cfg,row['id']);atomic(path,cache);return row['id'],cache
 try:
  with ThreadPoolExecutor(max_workers=a.workers) as pool:results=dict(pool.map(one,rows))
  assert source.read_bytes()==before,'source changed concurrently; refusing overwrite'
  for row in rows:row['native_top20_cache']=results[row['id']]
  tmp=source.with_suffix('.jsonl.native-cache-tmp');tmp.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows));os.replace(tmp,source)
  atomic(out/'manifest.json',{'status':'complete','count':len(rows),'identity':identity(cfg),'workers':a.workers,'elapsed_seconds':time.monotonic()-started,'fact_filter_usage':guard.report(),'gold_exposed':False})
 finally:
  if hasattr(rag,'close'):rag.close()
if __name__=='__main__':main()
