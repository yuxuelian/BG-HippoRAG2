#!/usr/bin/env python3
"""Gold-blind QA replay across predeclared thresholds using saved SEF probabilities."""
import argparse,hashlib,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests,yaml
from offline_analysis_common import DATASETS,ROOT,read_results,load_jsonl
from qa_answer_protocol import extract_final_answer
from conditional_qa_recovery import request_with_conditional_recovery


def atomic(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2));t.replace(p)

def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--source-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--reuse-root',type=Path,help='Read-only compatible smaller-prefix threshold result root');p.add_argument('--limit',type=int,choices=(1,10,100,1000),required=True);p.add_argument('--thresholds',nargs='+',type=float,default=[.05,.1,.2,.3,.5]);p.add_argument('--workers',type=int,default=5);p.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.workers<1 or any(x<0 or x>1 for x in a.thresholds) or len(set(a.thresholds))!=len(a.thresholds):raise ValueError('Invalid thresholds/workers')
 rows,contract=read_results(a.source_dir)
 if a.limit>len(rows):raise ValueError('Source does not contain requested complete prefix')
 rows=rows[:a.limit]
 if contract['dataset']!=a.dataset or any(not x['config'].get('sef_enabled') for x in rows):raise ValueError('Expected complete SEF source snapshot')
 if any([s['passage_key'] for s in x['sef_scores']]!=x['merged_passage_keys'] for x in rows):raise ValueError('Score/order mismatch')
 print(json.dumps({'dataset':a.dataset,'n':len(rows),'limit':a.limit,'thresholds':a.thresholds,'new_qa_calls_max':len(rows)*len(a.thresholds),'sef_calls':0,'source':str(a.source_dir),'scope':'same stored probabilities/candidate order; only threshold selection+QA changes'},indent=2))
 if not a.execute:return
 owner=(ROOT/'experiment/experiment_results/dcfrag-new-sef').resolve()
 if not a.output.resolve().is_relative_to(owner):raise ValueError('Output must be in new-SEF owned result root')
 if a.output.exists() and not a.output.is_dir():raise FileExistsError('Output is not a directory')
 cfg=yaml.safe_load(a.config.read_text());gen=cfg['model']['generate_llm'];a.output.mkdir(parents=True,exist_ok=True)
 import pyarrow.parquet as pq
 needed={k for r in rows for k in r['merged_passage_keys']};texts={}
 for shard in (Path(contract['index_root'])/'chunk_embeddings').glob('*.parquet'):
  for x in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
   if x['hash_id'] in needed:texts[x['hash_id']]=x['content']
 if needed!=set(texts):raise ValueError('Missing indexed text')
 for tau in a.thresholds:
  root=a.output/f'tau-{tau:.6f}';(root/'results').mkdir(parents=True,exist_ok=True);(root/'failed').mkdir(exist_ok=True)
  fp=hashlib.sha256(json.dumps({'source':str(a.source_dir.resolve()),'threshold':tau,'config':gen,'ids':[x['query_id'] for x in rows]},sort_keys=True).encode()).hexdigest()
  cp=root/'run-contract.json'
  if cp.exists() and json.loads(cp.read_text()).get('fingerprint')!=fp:raise ValueError('Incompatible existing threshold output')
  atomic(cp,{**contract,'limit':a.limit,'threshold':tau,'fingerprint':fp,'workers':a.workers,'runtime_gold_access':'none','cost_scope':'threshold_qa_replay'})
  if a.reuse_root:
   prior=a.reuse_root/f'tau-{tau:.6f}';prior_contract=json.loads((prior/'run-contract.json').read_text())
   if prior_contract['threshold']!=tau or prior_contract['limit']>=a.limit or prior_contract['dataset']!=a.dataset:raise ValueError('Invalid reuse threshold/prefix/dataset')
   n=prior_contract['limit'];old_ids=[x['query_id'] for x in rows[:n]]
   for src in rows[:n]:
    old=json.loads((prior/'results'/f'{src["query_id"]}.json').read_text())
    if old.get('status')!='completed' or old['query_id']!=src['query_id'] or old['question']!=src['question'] or old['merged_passage_keys']!=src['merged_passage_keys'] or old['sef_scores']!=src['sef_scores']:raise ValueError('Incompatible reused threshold item')
    expected=[s['passage_key'] for s in src['sef_scores'] if s['probability']>=tau]
    if not expected:expected=[max(src['sef_scores'],key=lambda s:s['probability'])['passage_key']]
    if old['final_context_passage_keys']!=expected:raise ValueError('Reused threshold selection mismatch')
    old['fingerprint']=fp;old['reused_from']=str(prior.resolve());atomic(root/'results'/f'{src["query_id"]}.json',old)
  def one(src):
   q=src['query_id'];target=root/'results'/f'{q}.json';body=None
   if target.exists():
    old=json.loads(target.read_text())
    if old.get('fingerprint')==fp and old.get('status')=='completed':return
    raise ValueError('Existing incompatible result')
   try:
    scores=src['sef_scores'];keys=[s['passage_key'] for s in scores if s['probability']>=tau];fallback=not keys
    if not keys:keys=[max(scores,key=lambda s:s['probability'])['passage_key']]
    ctx=[texts[k] for k in keys];prompt=''.join(f'Wikipedia Title: {x}\n\n' for x in ctx)+f'Question: {src["question"]}\nAnswer: '
    tick=time.perf_counter();payload={'model':gen['chat_model'],'messages':[{'role':'system','content':'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'},{'role':'user','content':prompt}],'temperature':gen['temperature'],'max_tokens':gen['max_tokens'],**gen['extra_body']};body,recovery=request_with_conditional_recovery(gen['api_base'],payload);ch=body['choices'][0];meta={**body.get('usage',{}),'finish_reason':ch['finish_reason']};ans,protocol=extract_final_answer(ch['message']['content'],meta)
    row={k:src[k] for k in ('query_id','question','candidate_passage_keys','merged_passage_keys','graph_top10_passage_keys','dense_candidate_top30_passage_keys','dense_rerank_top10_passage_keys') if k in src};row.update({'status':'completed','fingerprint':fp,'answer':ans,'config':{**src['config'],'sef_threshold':tau},'sef_scores':scores,'final_context_passage_keys':keys,'sef_empty_context_fallback':fallback,'pre_filter_context_count':len(scores),'post_filter_context_count':len(keys),'filtered_context_count':len(scores)-len(keys),'context_count':len(keys),'context_characters':sum(map(len,ctx)),'estimated_context_tokens':sum(map(len,ctx))//4,'qa':{'metadata':meta,'answer_protocol':protocol if not recovery['used'] else 'conditional_structured_retry','cache_hit':False},'conditional_fallback':recovery,'cost':{'qa_calls':1+int(recovery['used']),'dense_reranker_calls':0},'cost_scope':'threshold_qa_replay','runtime':{'total_seconds':time.perf_counter()-tick,'qa_seconds':time.perf_counter()-tick}});atomic(target,row)
   except Exception as e:atomic(root/'failed'/f'{q}.json',{'query_id':q,'status':'failed','error':repr(e),'raw_response':body})
  with ThreadPoolExecutor(max_workers=a.workers) as ex:
   for i in range(0,len(rows),a.workers):list(ex.map(one,rows[i:i+a.workers]))
  n=len(list((root/'results').glob('*.json')))
  if n==len(rows):atomic(root/'closed.json',{'status':'closed','items':n,'fallback_items':sum(bool(json.loads(x.read_text()).get('sef_empty_context_fallback')) for x in (root/'results').glob('*.json'))})
  else:raise SystemExit('Incomplete threshold arm')
if __name__=='__main__':main()
