"""Native top-K coverage probe: ten query threads share one read-only index.
No answer generation; native fact filtering may call the model.
"""
import argparse,json,hashlib
from pathlib import Path
from common import OUTPUT,atomic

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--manifest',type=Path,required=True);ap.add_argument('--name',required=True);ap.add_argument('--topk',type=int,default=10);ap.add_argument('--workers',type=int,default=10);a=ap.parse_args()
 assert a.workers>0
 import sys;sys.path.insert(0,'.')
 cfg=json.loads(a.manifest.read_text())
 from factory import create
 rag,ev=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(OUTPUT/'cache'/a.name/cfg['dataset']))
 from hipporag.utils.misc_utils import compute_mdhash_id
 rows=[json.loads(l) for l in Path(cfg['runtime']).read_text().splitlines() if l.strip()]
 checkpoint=OUTPUT/'coverage'/a.name/(cfg['dataset']+f'-native{a.topk}-checkpoint.json')
 out=json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
 from native_cache import load,decode
 caches=load(cfg)
 from concurrent.futures import ThreadPoolExecutor
 from threading import Lock
 lock=Lock()
 todo=[row for row in rows if row['id'] not in out]
 assert set(out)<={row['id'] for row in rows},'checkpoint contains unknown IDs'
 def one(row):
  sol=decode(caches.get(row['id']),cfg,row,top_k=a.topk)
  if sol is None:sol=rag.retrieve([row['question']],num_to_retrieve=a.topk)[0]
  ids=[compute_mdhash_id(p,prefix='chunk-') for p in sol.docs[:a.topk]]
  assert len(ids)==a.topk and len(set(ids))==a.topk
  with lock:
   out[row['id']]=ids
   atomic(checkpoint,out)
 try:
  with ThreadPoolExecutor(max_workers=a.workers) as pool:list(pool.map(one,todo))
  assert len(out)==len(rows)
 finally:
  if hasattr(rag,'close'):rag.close()
 path=OUTPUT/'coverage'/a.name/(cfg['dataset']+f'-native{a.topk}.json');path.parent.mkdir(parents=True,exist_ok=True);assert not path.exists();atomic(path,out);print(path)
if __name__=='__main__':main()
