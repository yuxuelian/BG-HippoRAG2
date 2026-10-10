#!/usr/bin/env python3
"""Evaluate one SEF checkpoint through the local inference service (no local weights)."""
from __future__ import annotations
import argparse,json
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import requests
from sklearn.metrics import accuracy_score,precision_recall_fscore_support,roc_auc_score

def main():
 p=argparse.ArgumentParser();p.add_argument('--pairs',type=Path,required=True);p.add_argument('--endpoint',required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--workers',type=int,default=10);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 status=requests.get(a.endpoint.rstrip('/')+'/status',timeout=10).json()
 if status.get('checkpoint')!=str(a.checkpoint):raise SystemExit(f'service checkpoint mismatch: {status}')
 rows=[json.loads(x) for x in a.pairs.open() if x.strip()]
 def one(i_r):
  i,r=i_r;resp=requests.post(a.endpoint.rstrip('/')+'/score',json={'candidate_id':f'eval:{i}:{r["pair_id"]}','input_text':r['input_text'],'timeout_seconds':60},timeout=65).json()
  if 'probability' not in resp:raise RuntimeError(resp)
  return r['label'],float(resp['probability'])
 out=[]
 with ThreadPoolExecutor(max_workers=a.workers) as ex:
  futures=[ex.submit(one,x) for x in enumerate(rows)]
  for n,f in enumerate(as_completed(futures),1):
   out.append(f.result())
   if n%500==0:print(f'evaluated {n}/{len(rows)}',flush=True)
 labels=[x[0] for x in out];probs=[x[1] for x in out];pred=[int(x>=.5) for x in probs]
 pr,re,f1,_=precision_recall_fscore_support(labels,pred,average='binary',zero_division=0)
 result={'checkpoint':str(a.checkpoint),'n':len(labels),'threshold':.5,'accuracy':accuracy_score(labels,pred),'precision':pr,'recall':re,'f1':f1,'auroc':roc_auc_score(labels,probs),'service_status':status}
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
