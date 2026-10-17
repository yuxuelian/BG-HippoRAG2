#!/usr/bin/env python3
"""Three dataset threads, resumable offline decomposition; no index/model weights loaded."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import threading
import time
import yaml

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
sys.path.insert(0,str(ROOT/'src'))
from hipporag.decomposition_prompt import decomposition_messages, decomposition_question, PROMPT_VERSION
from hipporag.question_planner import QuestionPlanner
from hipporag.thinking_config import component_generation_body
from hipporag.offline_decomposition import validate_decomposition

OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
FIELD='decomposed_questions'
DATASETS=('hotpotqa','two_wiki','musique')
SCHEMA={'type':'object','properties':{'subquestions':{'type':'array','items':{'type':'string'},'minItems':1,'maxItems':4}},'required':['subquestions'],'additionalProperties':False}
STOP=threading.Event()
BUDGET_LOCK=threading.Lock()

def now():return datetime.now(timezone.utc).isoformat()
def load(path):return json.loads(path.read_text())
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix(path.suffix+'.tmp')
 with tmp.open('w') as stream:
  stream.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n');stream.flush();os.fsync(stream.fileno())
 tmp.replace(path)
def valid_array(value,question):return validate_decomposition(value,question)
def decode(raw,question):
 obj=json.loads(raw)
 if not isinstance(obj,dict) or set(obj)!={'subquestions'} or not valid_array(obj['subquestions'],question):raise ValueError('Invalid decomposition array')
 return [q.strip() for q in obj['subquestions']]
def export_jsonl(out,dataset,rows):
 records=[];counts=Counter()
 for row in rows:
  path=out/'items'/dataset/(row['id']+'.json')
  item=load(path) if path.exists() else row
  assert item['id']==row['id'] and item['question']==row['question']
  records.append(json.dumps(item,ensure_ascii=False))
  counts['complete' if valid_array(item.get(FIELD),row['question']) else 'missing']+=1
 tmp=out/(dataset+'.jsonl.tmp')
 with tmp.open('w') as stream:
  stream.write('\n'.join(records)+'\n');stream.flush();os.fsync(stream.fileno())
 tmp.replace(out/(dataset+'.jsonl'))
 atomic(out/(dataset+'-status.json'),{'at':now(),'requested':len(rows),**counts})
 return dict(counts)

def cached_array(saved,question,cfg):
 messages=saved['request']['messages']
 try:original=json.loads(messages[-1]['content'])['question']
 except (ValueError,TypeError,KeyError):original=decomposition_question(messages)
 if original!=question:raise ValueError('Cached question identity mismatch')
 if saved['request'].get('model')!=cfg['chat_model']:raise ValueError('Cached model mismatch')
 if saved.get('status')!='responded':return None
 if saved['metadata'].get('finish_reason')!='stop':return None
 try:return decode(saved['raw'],question)
 except (ValueError,TypeError):return None

def reserve(ds,qid,request,planpath):
 """One ledger per attempt; preserve uncertain history before authorized resend."""
 (OWNER/'locks').mkdir(parents=True,exist_ok=True)
 with BUDGET_LOCK, (OWNER/'locks/planner-budget.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  ledger=OWNER/'external-call-ledger';ledger.mkdir(parents=True,exist_ok=True)
  entries=list(ledger.glob('*.json'))
  base=ds+'-'+qid
  prior=[p for p in entries if p.stem==base or p.stem.startswith(base+'--attempt-')]
  if any(load(p).get('status')!='responded' for p in prior):
   auth=load(OWNER/'DECOMPOSITION_RETRY_AUTHORIZATION.json')
   if not auth.get('approved') or not auth.get('allow_uncertain_resend'):raise RuntimeError('Uncertain resend not authorized')
  reservation=ledger/(base+'.json' if not prior else base+'--attempt-'+str(len(prior)+1)+'.json')
  if reservation.exists():raise RuntimeError('Attempt reservation collision')
  # Preserve previous raw response when rerunning an explicitly failed item.
  if planpath.exists():
   atomic(OWNER/'plan-attempt-history'/ds/qid/(reservation.stem+'.json'),load(planpath))
  atomic(reservation,{'status':'started','dataset':ds,'query_id':qid,'request_sha256':digest(request),'at':now()})
  atomic(planpath,{'status':'started','request':request,'at':now(),'reservation':str(reservation)})
  return reservation

def process_dataset(ds,rows,args,out,cfg,body,client_factory=QuestionPlanner):
 """Exactly one dataset/thread and one HTTP client; retries only on a later run."""
 counts=Counter();client=None;consecutive_failures=0
 # An already enriched JSONL can restore individual JSONs; never read Gold into requests.
 exported={}
 if (out/(ds+'.jsonl')).exists():
  exported={r['id']:r for r in map(json.loads,(out/(ds+'.jsonl')).read_text().splitlines())}
 try:
  for row in rows:
   if STOP.is_set():break
   qid=row['id'];q=row['question'];target=out/'items'/ds/(qid+'.json');errorpath=out/'failures'/ds/(qid+'.json')
   sent=False
   try:
    if target.exists():
     prior=load(target)
     if prior['id']!=qid or prior['question']!=q:raise ValueError('Per-item identity mismatch')
     if valid_array(prior.get(FIELD),q):
      counts['skipped']+=1;continue
    source_row=exported.get(qid,row)
    if source_row['question']!=q:raise ValueError('JSONL question identity mismatch')
    planpath=OWNER/'global-plans'/ds/(qid+'.json')
    source='existing_array';version='source_array';array=source_row.get(FIELD)
    if not valid_array(array,q):
     array=None
     if planpath.exists():
      saved=load(planpath);array=cached_array(saved,q,cfg)
      source=str(planpath);version=saved.get('prompt_version','reused_prior_prompt')
     if array is None:
      if args.reuse_only:counts['pending']+=1;continue
      request={'messages':decomposition_messages(q),'schema':SCHEMA,'budget':int(cfg['max_tokens']),'model':cfg['chat_model'],'endpoint':cfg['api_base'],'extra_body':body}
      if client is None:client=client_factory(cfg['chat_model'],cfg['api_base'],'DS_API_KEY',timeout=float(cfg.get('timeout',120)),extra_body=body)
      reservation=reserve(ds,qid,request,planpath);sent=True;counts['new_calls']+=1
      try:raw,meta=client(request['messages'],SCHEMA,request['budget'])
      except Exception as error:
       atomic(planpath,{'status':'uncertain','request':request,'error':repr(error),'at':now()})
       atomic(reservation,{'status':'uncertain','dataset':ds,'query_id':qid,'error':repr(error),'counts_against_cap':True,'at':now()})
       raise
      atomic(planpath,{'status':'responded','request':request,'raw':raw,'metadata':meta,'at':now(),'prompt_version':PROMPT_VERSION})
      atomic(reservation,{'status':'responded','dataset':ds,'query_id':qid,'metadata':meta,'at':now()})
      if meta.get('finish_reason')!='stop':raise RuntimeError('Truncated plan; retry eligible on next run')
      array=decode(raw,q);source=str(planpath);version=PROMPT_VERSION
    atomic(target,{**row,FIELD:array,'decomposition_metadata':{'source':source,'prompt_version':version,'model':cfg['chat_model'],'at':now()}})
    if errorpath.exists():errorpath.unlink()
    counts['saved']+=1;consecutive_failures=0
    export_jsonl(out,ds,rows)
    print('SAVED_AND_JSONL_WRITTEN',ds,qid,version,flush=True)
   except Exception as error:
    atomic(errorpath,{'id':qid,'question':q,'error':repr(error),'at':now(),'retry_policy':'one attempt per missing item this invocation; next invocation retries uncertain; history preserved'})
    counts['failed']+=1;consecutive_failures+=1
    export_jsonl(out,ds,rows)
    print('FAILED',ds,qid,repr(error),flush=True)
    if consecutive_failures>=5:
     STOP.set();print('STOP five consecutive failures',ds,flush=True);break
   finally:
    # Cached/skipped rows consume no provider capacity, so do not sleep for them.
    if sent:time.sleep(args.delay_seconds)
 finally:
  if client is not None:client.close()
  summary=export_jsonl(out,ds,rows)
  atomic(out/(ds+'-execution.json'),{'at':now(),**counts,**summary,'thread':threading.current_thread().name})
 return counts

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--preflight-only',action='store_true');ap.add_argument('--reuse-only',action='store_true');ap.add_argument('--delay-seconds',type=float,default=1.0);args=ap.parse_args()
 if args.delay_seconds<1:raise ValueError('Delay must be at least one second')
 out=OWNER/'decomposed-questions';out.mkdir(parents=True,exist_ok=True)
 signal.signal(signal.SIGTERM,lambda *unused:STOP.set())
 signal.signal(signal.SIGINT,lambda *unused:STOP.set())
 with (out/'run.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  run(args,out)
def run(args,out):
 cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['ds_llm']
 if cfg['chat_model']!='deepseek-flash':raise ValueError('Expected deepseek-flash')
 auth=load(OWNER/'AUTHORIZATION.json')
 retry_auth=load(OWNER/'DECOMPOSITION_RETRY_AUTHORIZATION.json')
 if not auth['approved'] or not retry_auth.get('approved') or not retry_auth.get('supersedes_3000_total_call_cap'):
  raise ValueError('Scoped decomposition retry approval missing')
 for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
  if '=' in line and not line.lstrip().startswith('#'):
   k,v=line.removeprefix('export ').split('=',1)
   if k.strip()=='DS_API_KEY':os.environ[k.strip()]=v.strip().strip('\"\'')
 body=component_generation_body(cfg.get('extra_body'),'planner');rows_by_dataset={}
 for ds in DATASETS:
  rows=[json.loads(line) for line in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.jsonl').read_text().splitlines()]
  assert len(rows)==1000 and len({r['id'] for r in rows})==1000
  runtime=[json.loads(line) for line in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()][:1000]
  assert [(r['id'],r['question']) for r in rows]==[(r['id'],r['question']) for r in runtime]
  rows_by_dataset[ds]=rows
 if args.preflight_only:
  print('PREFLIGHT PASS 3000 identities; threads3/dataset1; delay',args.delay_seconds,'reserved',len(list((OWNER/'external-call-ledger').glob('*.json'))),flush=True);return
 totals=Counter()
 try:
  with ThreadPoolExecutor(max_workers=3,thread_name_prefix='decomposition') as executor:
   futures=[executor.submit(process_dataset,ds,rows,args,out,cfg,body) for ds,rows in rows_by_dataset.items()]
   for future in futures:totals.update(future.result())
 finally:
  atomic(out/'run-status.json',{'at':now(),'status':'stopped' if STOP.is_set() else 'completed','workers':3,'datasets_per_thread':1,'delay_seconds':args.delay_seconds,**totals,'external_reserved':len(list((OWNER/'external-call-ledger').glob('*.json')))})
if __name__=='__main__':main()
