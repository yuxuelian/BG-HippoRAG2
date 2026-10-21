"""Retrieval-only coverage probe: Native top-K passage IDs for the fixed 100 questions.
Sends no generation requests; useful for equal-K coverage controls.
"""
import argparse,json,hashlib
from pathlib import Path
from common import OUTPUT,atomic

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--manifest',type=Path,required=True);ap.add_argument('--name',required=True);ap.add_argument('--topk',type=int,default=10);a=ap.parse_args()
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
 try:
  for row in rows:
   if row['id'] in out:continue
   sol=decode(caches.get(row['id']),cfg,row,top_k=a.topk)
   if sol is None:sol=rag.retrieve([row['question']],num_to_retrieve=a.topk)[0]
   out[row['id']]=[compute_mdhash_id(p,prefix='chunk-') for p in sol.docs[:a.topk]]
   atomic(checkpoint,out)
 finally:
  if hasattr(rag,'close'):rag.close()
 path=OUTPUT/'coverage'/a.name/(cfg['dataset']+f'-native{a.topk}.json');path.parent.mkdir(parents=True,exist_ok=True);assert not path.exists();atomic(path,out);print(path)
if __name__=='__main__':main()
