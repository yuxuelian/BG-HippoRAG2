#!/usr/bin/env python3
"""QA replay for Native rank prefix matched to DCD+Dense-SEF context count."""
import argparse,hashlib,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests,yaml
from offline_analysis_common import ROOT,read_results,DATASETS
from qa_answer_protocol import extract_final_answer
from conditional_qa_recovery import request_with_conditional_recovery

def atomic(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2));t.replace(p)
def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--native-dir',type=Path,required=True);p.add_argument('--dcd-sef-dir',type=Path,required=True);p.add_argument('--config',type=Path,required=True);p.add_argument('--reuse-dir',type=Path,help='Read-only compatible Native@x_D smoke prefix');p.add_argument('--limit',type=int,choices=(1,10,100,1000),required=True);p.add_argument('--workers',type=int,default=8);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.workers<1:raise ValueError('Invalid workers')
 nrows,nc=read_results(a.native_dir);drows,dc=read_results(a.dcd_sef_dir);nrows=nrows[:a.limit];drows=drows[:a.limit]
 if nc['dataset']!=a.dataset or dc['dataset']!=a.dataset or nc['index_fingerprint']!=dc['index_fingerprint']:raise ValueError('Dataset/index mismatch')
 selected=[]
 for n,d in zip(nrows,drows):
  if n['query_id']!=d['query_id'] or n['question']!=d['question']:raise ValueError('Ordered question mismatch')
  x=len(d['final_context_passage_keys']);pool=n['merged_passage_keys']
  if n['config'].get('dcd_enabled') or n['config'].get('sef_enabled') or len(pool)!=20:raise ValueError('Expected Native20 unfiltered source')
  if x<1 or x>20:raise ValueError('Invalid DCD+SEF final count')
  selected.append((n,d,pool[:x]))
 print(json.dumps({'dataset':a.dataset,'n':a.limit,'new_qa_calls_max':a.limit,'workers':a.workers,'control':'Native rank[:x_D(q)], x_D from matching DCD+Dense-SEF final count','same_count_guaranteed':True},indent=2))
 if not a.execute:return
 if a.output.exists() and not a.output.is_dir():raise FileExistsError('Output is not directory')
 cfg=yaml.safe_load(a.config.read_text())['model']['generate_llm'];a.output.mkdir(parents=True,exist_ok=True);(a.output/'results').mkdir(exist_ok=True);(a.output/'failed').mkdir(exist_ok=True)
 import pyarrow.parquet as pq
 needed={k for _,_,ks in selected for k in ks};texts={}
 for shard in (Path(nc['index_root'])/'chunk_embeddings').glob('*.parquet'):
  for r in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
   if r['hash_id'] in needed:texts[r['hash_id']]=r['content']
 if set(texts)!=needed:raise ValueError('Missing texts')
 fp=hashlib.sha256(json.dumps({'native':str(a.native_dir.resolve()),'dcd_sef':str(a.dcd_sef_dir.resolve()),'ids':[n['query_id'] for n,_,_ in selected],'counts':[len(k) for _,_,k in selected],'config':cfg},sort_keys=True).encode()).hexdigest()
 cp=a.output/'run-contract.json'
 if cp.exists() and json.loads(cp.read_text()).get('fingerprint')!=fp:raise ValueError('Incompatible existing output')
 atomic(cp,{**nc,'limit':a.limit,'fingerprint':fp,'control':'Native@x_D(q)','dcd_sef_source':str(a.dcd_sef_dir.resolve()),'runtime_gold_access':'none','workers':a.workers})
 if a.reuse_dir:
  oldc=json.loads((a.reuse_dir/'run-contract.json').read_text())
  if oldc['limit']>=a.limit:raise ValueError('Reuse prefix must be smaller')
  n=oldc['limit']
  for src in selected[:n]:
   old=json.loads((a.reuse_dir/'results'/f'{src[0]["query_id"]}.json').read_text())
   if old.get('status')!='completed' or old['question']!=src[0]['question'] or old['final_context_passage_keys']!=src[2]:raise ValueError('Incompatible reused Native@x_D item')
   old['fingerprint']=fp;old['reused_from']=str(a.reuse_dir.resolve());atomic(a.output/'results'/f'{old["query_id"]}.json',old)
 def one(tup):
  n,d,keys=tup;q=n['query_id'];target=a.output/'results'/f'{q}.json'
  if target.exists():return
  try:
   ctx=[texts[k] for k in keys];prompt=''.join(f'Wikipedia Title: {x}\n\n' for x in ctx)+f'Question: {n["question"]}\nAnswer: '
   tick=time.perf_counter();payload={'model':cfg['chat_model'],'messages':[{'role':'system','content':'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'},{'role':'user','content':prompt}],'temperature':cfg['temperature'],'max_tokens':cfg['max_tokens'],**cfg['extra_body']};body,recovery=request_with_conditional_recovery(cfg['api_base'],payload);ch=body['choices'][0];meta={**body.get('usage',{}),'finish_reason':ch['finish_reason']};ans,protocol=extract_final_answer(ch['message']['content'],meta)
   row={k:n[k] for k in ('query_id','question','candidate_passage_keys','merged_passage_keys')};row.update({'status':'completed','fingerprint':fp,'answer':ans,'control':'Native@x_D(q)','matching_dcd_sef_context_count':len(d['final_context_passage_keys']),'final_context_passage_keys':keys,'context_count':len(keys),'pre_filter_context_count':20,'post_filter_context_count':len(keys),'filtered_context_count':20-len(keys),'context_characters':sum(map(len,ctx)),'estimated_context_tokens':sum(map(len,ctx))//4,'qa':{'metadata':meta,'answer_protocol':protocol if not recovery['used'] else 'conditional_structured_retry','cache_hit':False},'conditional_fallback':recovery,'cost':{'qa_calls':1+int(recovery['used']),'dense_reranker_calls':0},'cost_scope':'native_prefix_matched_dcd_sef_count_qa_replay','runtime':{'total_seconds':time.perf_counter()-tick,'qa_seconds':time.perf_counter()-tick}});atomic(target,row)
  except Exception as e:atomic(a.output/'failed'/f'{q}.json',{'query_id':q,'status':'failed','error':repr(e)})
 with ThreadPoolExecutor(max_workers=a.workers) as ex:
  for i in range(0,len(selected),a.workers):list(ex.map(one,selected[i:i+a.workers]))
 count=len(list((a.output/'results').glob('*.json')))
 if count==a.limit:atomic(a.output/'closed.json',{'status':'closed','items':count,'equal_count_verified':True})
 else:raise SystemExit('Incomplete; preserve failures')
if __name__=='__main__':main()
