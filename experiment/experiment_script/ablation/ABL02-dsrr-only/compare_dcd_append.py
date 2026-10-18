#!/usr/bin/env python3
"""Unconditional Native15 vs additive Dense5 vs Native20, frozen-candidate replay.
Runtime and Gold evaluation MUST execute in separate processes.
"""
import argparse, hashlib, json, subprocess, time, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import httpx
import yaml
import pyarrow.parquet as pq
from hipporag.line_qa_protocol import ANSWER_INSTRUCTION, parse_answer
from hipporag.thinking_config import component_generation_body
from runtime_projection import GOLD_DENYLIST

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/dcd-native15-append-20261018-v2'
PROJECTION=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only/runtime-projections-v3/hotpotqa-100.jsonl'
INDEX=ROOT/'experiment/shared/02_indexs/hotpotqa'
ARMS=('native15','native15_dense5','native20')
def load(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True); t=p.with_suffix('.tmp'); t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def selections(row):
 s=row['initial_contexts'];n=s['native_top30'];d=s['dense_top5']
 if len(n)<20 or len(set(n))!=len(n) or len(d)!=5:raise ValueError('invalid candidate ranking')
 return {'native15':n[:15],'native15_dense5':list(dict.fromkeys(n[:15]+d)),'native20':n[:20]}
def records():
 rows=[json.loads(l) for l in PROJECTION.read_text().splitlines() if l.strip()]
 for row in rows:
  if set(row)&GOLD_DENYLIST or set(row)!={'id','question','initial_contexts','decomposed_questions'}:raise ValueError('Gold-blind schema violation')
 return rows

def runtime(limit,workers):
 out=OWNER/f'smoke-{limit}'; rows=records()[:limit]
 if len(rows)!=limit or len({r['id'] for r in rows})!=limit:raise ValueError('bad prefix')
 # Read text columns only; no graph/vector/embedding/model weights are loaded.
 seal=load(INDEX/'SEALED.json');native=INDEX/Path(seal['native_index_manifest']).parent
 table=pq.read_table(native/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
 needed={k for r in rows for keys in selections(r).values() for k in keys}
 texts={k:t for k,t in zip(table['hash_id'].to_pylist(),table['content'].to_pylist()) if k in needed};del table
 if set(texts)!=needed:raise ValueError('missing chunk text')
 m=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['generate_llm']
 body=component_generation_body(m['extra_body'],'QA'); endpoint=m['api_base'].rstrip('/')
 if not endpoint.startswith('http://127.0.0.1:') or body['enable_thinking']:raise ValueError('require local non-thinking model')
 prompt='Answer the question using only the provided passages. Cite passage IDs exactly. '+ANSWER_INSTRUCTION
 contract={'experiment':OWNER.name,'stage':f'smoke-{limit}','dataset':'hotpotqa','commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'script_sha256':sha(__file__),'projection_sha256':sha(PROJECTION),'projection_manifest_sha256':sha(PROJECTION.with_suffix('.manifest.json')),'sealed_index_sha256':sha(INDEX/'SEALED.json'),'text_store_sha256':sha(native/'chunk_embeddings/vdb_chunk.parquet'),'ordered_ids':[r['id'] for r in rows],'arms':ARMS,'model':m['chat_model'],'endpoint':endpoint,'body':body,'prompt':prompt,'temperature':0,'max_tokens':int(m['max_tokens']),'input_budget':8000,'context_window':16384,'workers':workers,'runtime_gold_access':'none_at_runtime','SEF':False,'DSRR':False,'dedupe':'stable chunk ID; Native15 prefix preserved','cost_scope':'frozen-retrieval replay; no retrieval latency','retry_limit':0}
 fp=digest(contract)
 if (out/'run-manifest.json').exists() and load(out/'run-manifest.json')!=json.loads(json.dumps(contract)):raise ValueError('contract drift')
 atomic(out/'run-manifest.json',contract)
 with httpx.Client(timeout=30,follow_redirects=False) as c:
  x=c.get(endpoint+'/models');x.raise_for_status()
  if m['chat_model'] not in [v['id'] for v in x.json()['data']]:raise ValueError('model mismatch')
 lock=threading.Lock();active=0;peak=0;started=time.monotonic()
 for arm in ARMS:
  def one(row):
   nonlocal active,peak
   p=out/arm/'items'/f'{row["id"]}.json'
   if p.exists():
    prev=load(p)
    if prev.get('status')=='success' and prev.get('contract')==fp:return
    raise ValueError('incompatible prior item')
   keys=selections(row)[arm]
   if arm=='native15_dense5' and keys[:15]!=selections(row)['native15']:raise ValueError('Native15 prefix loss')
   aliases={f'P{i+1}':k for i,k in enumerate(keys)}
   messages=[{'role':'system','content':prompt},{'role':'user','content':json.dumps({'question':row['question'],'passages':[{'id':alias,'text':texts[k]} for alias,k in aliases.items()]},ensure_ascii=False)}]
   payload={**body,'model':m['chat_model'],'messages':messages,'temperature':0,'max_tokens':int(m['max_tokens'])}
   with lock:active+=1;peak=max(peak,active)
   try:
    with httpx.Client(timeout=240,follow_redirects=False) as c:
     token=c.post('http://127.0.0.1:12030/tokenize',json={'model':m['chat_model'],'messages':messages,'add_generation_prompt':True,'chat_template_kwargs':body['chat_template_kwargs']});token.raise_for_status();count=token.json()['count']
     if count>8000 or count+int(m['max_tokens'])>16384:raise ValueError('input exceeds fixed budget; no truncation allowed')
     atomic(out/arm/'requests'/f'{row["id"]}.json',{'status':'started','payload':payload,'input_tokens':count})
     start=time.monotonic();x=c.post(endpoint+'/chat/completions',json=payload)
     saved={'status':'responded','payload':payload,'http_status':x.status_code,'response':x.json(),'seconds':time.monotonic()-start,'input_tokens':count}
     atomic(out/arm/'requests'/f'{row["id"]}.json',saved);x.raise_for_status()
    response=saved['response'];choice=response['choices'][0]
    if choice['finish_reason']!='stop':raise ValueError('incomplete response')
    result=parse_answer(choice['message']['content'])
    if not set(result['evidence_ids'])<=set(aliases):raise ValueError('invalid evidence alias')
    result['evidence_ids']=[aliases[k] for k in result['evidence_ids']]
    usage=response['usage']
    if not all(isinstance(usage.get(k),int) for k in ('prompt_tokens','completion_tokens','total_tokens')):raise ValueError('missing actual usage')
    atomic(p,{'status':'success','contract':fp,'query_id':row['id'],'question':row['question'],'arm':arm,'answer':result['answer'] or 'Unknown','answerable':result['answerable'],'context_ids':keys,'citation_aliases':aliases,'context_characters':sum(len(texts[k]) for k in keys),'context_tokens':count,'usage':usage,'seconds':saved['seconds'],'request':str(out/arm/'requests'/f'{row["id"]}.json'),'runtime_gold_access':'none_at_runtime'})
   finally:
    with lock:active-=1
  # executor.map consumes rows in canonical order; each worker writes atomically.
  with ThreadPoolExecutor(max_workers=workers) as pool:list(pool.map(one,rows))
 atomic(out/'closed.json',{'requested_per_arm':limit,'completed_per_arm':{a:len(list((out/a/'items').glob('*.json'))) for a in ARMS},'peak_active':peak,'workers':workers,'seconds':time.monotonic()-started,'at':datetime.now(timezone.utc).isoformat(),'runtime_gold_access':'none_at_runtime'})
 print(f'Runtime complete: {out}',flush=True)

def evaluate(limit):
 from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
 out=OWNER/f'smoke-{limit}';manifest=load(out/'run-manifest.json');fp=digest(manifest)
 if not (out/'closed.json').exists():raise ValueError('runtime must complete before Gold evaluation')
 ids=manifest['ordered_ids']; gold={r['id']:r for r in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.jsonl').read_text().splitlines())}
 evidence={}
 for r in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl').read_text().splitlines()):
  e=r.get('gold_evidence') or r['official_evidence'];evidence[r['id']]={'chunk-'+hashlib.md5((v['title']+'\n'+v['text']).encode()).hexdigest() for v in e['evidence']}
 arms={};allitems={}
 for arm in ARMS:
  items=[load(out/arm/'items'/f'{qid}.json') for qid in ids]
  if any(x['status']!='success' or x['contract']!=fp or x['query_id']!=qid for qid,x in zip(ids,items)):raise ValueError('item accounting')
  rows=[]
  for x in items:
   refs=gold[x['query_id']].get('answers',gold[x['query_id']].get('answer'));refs=refs if isinstance(refs,list) else [refs]
   em=QAExactMatch().calculate_metric_scores([refs],[x['answer']])[0];f1=QAF1Score().calculate_metric_scores([refs],[x['answer']])[0]
   g=evidence[x['query_id']];ks=x['context_ids']
   if not g:raise ValueError('missing evidence')
   rows.append({'id':x['query_id'],'em':float(next(iter(em.values()))),'f1':float(next(iter(f1.values()))),'er':len(set(ks)&g)/len(g),'fcr':float(g<=set(ks)),**{f'recall_at_{k}':len(set(ks[:k])&g)/len(g) for k in (1,2,5)},'coverage_at_5':len(set(ks[:5])&g)/len(g),'full_support_at_5':float(g<=set(ks[:5]))})
  s={k:sum(r[k] for r in rows)/limit for k in rows[0] if k!='id'}
  s.update(completed=limit,failed=0,duplicates=0,calls=limit,average_k=sum(len(x['context_ids']) for x in items)/limit,average_context_tokens=sum(x['context_tokens'] for x in items)/limit,seconds=sum(x['seconds'] for x in items),per_item=rows)
  for k in ('prompt_tokens','completion_tokens','total_tokens'):s[k]=sum(x['usage'][k] for x in items)
  arms[arm]=s;allitems[arm]=items
 comparisons={}
 for a,b in (('native15','native15_dense5'),('native20','native15_dense5')):
  changes=[];w=t=l=0
  for x,y,m,n in zip(arms[a]['per_item'],arms[b]['per_item'],allitems[a],allitems[b]):
   delta=y['f1']-x['f1'];w+=delta>1e-12;l+=delta< -1e-12;t+=abs(delta)<=1e-12
   if a=='native15' and (not set(m['context_ids'])<=set(n['context_ids']) or y['er']+1e-12<x['er']):raise ValueError('append monotonicity violation')
   if delta or m['answer']!=n['answer']:changes.append({'id':x['id'],'f1_delta':delta,'before_answer':m['answer'],'after_answer':n['answer'],'before_context_ids':m['context_ids'],'after_context_ids':n['context_ids'],'before_metrics':x,'after_metrics':y,'before_request':m['request'],'after_request':n['request']})
  comparisons[b+'-minus-'+a]={'f1_delta':arms[b]['f1']-arms[a]['f1'],'em_delta':arms[b]['em']-arms[a]['em'],'er_delta':arms[b]['er']-arms[a]['er'],'fcr_delta':arms[b]['fcr']-arms[a]['fcr'],'wins_ties_losses':[w,t,l],'changed_items':changes}
 summary={'dataset':'hotpotqa','stage':f'smoke-{limit}','requested_per_arm':limit,'arms':arms,'comparisons':comparisons,'protocol':'complete; runtime process exited before offline Gold access','cost_scope':'snapshot replay only','contract_sha256':fp,'latency':load(out/'closed.json')}
 atomic(out/'offline-metrics.json',summary)
 print(json.dumps({a:{k:v for k,v in s.items() if k!='per_item'} for a,s in arms.items()},indent=2),flush=True)
 register=ROOT/'docs/rag-experiment-metrics-register.md'
 with register.open('a') as f:f.write(f'\n| {datetime.now(timezone.utc).isoformat()} | {OWNER.name} | smoke-{limit} | {limit}/{limit} per 3 arms | {out}/offline-metrics.json | {out} | {manifest["commit"]}; unconditional Native15/Dense5 append; SEF/DSRR off | completed; Gold offline separate process; replay-only; hold |\n')

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--mode',choices=('runtime','evaluate'),required=True);p.add_argument('--limit',type=int,choices=(1,100),required=True);p.add_argument('--workers',type=int,default=10);a=p.parse_args()
 if a.mode=='runtime':runtime(a.limit,a.workers)
 else:evaluate(a.limit)
