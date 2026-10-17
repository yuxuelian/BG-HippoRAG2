#!/usr/bin/env python3
"""Offline single-shot decomposition. Owned enriched JSONL; shared inputs never edited."""
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import yaml

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
sys.path.insert(0,str(ROOT/'src'))
from hipporag.decomposition_prompt import decomposition_messages, PROMPT_VERSION
from hipporag.question_planner import QuestionPlanner
from hipporag.thinking_config import component_generation_body
from hipporag.offline_decomposition import validate_decomposition

OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
FIELD='decomposed_questions'
DATASETS=('hotpotqa','two_wiki','musique')
SCHEMA={'type':'object','properties':{'subquestions':{'type':'array','items':{'type':'string'},'minItems':1,'maxItems':4}},'required':['subquestions'],'additionalProperties':False}
def now():return datetime.now(timezone.utc).isoformat()
def load(path):return json.loads(path.read_text())
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def valid_array(value,question):
 return validate_decomposition(value,question)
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
 tmp=out/(dataset+'.jsonl.tmp');tmp.write_text('\n'.join(records)+'\n');tmp.replace(out/(dataset+'.jsonl'))
 atomic(out/(dataset+'-status.json'),{'at':now(),'requested':len(rows),**counts})
 return dict(counts)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--preflight-only',action='store_true');ap.add_argument('--reuse-only',action='store_true');args=ap.parse_args()
 out=OWNER/'decomposed-questions';out.mkdir(parents=True,exist_ok=True)
 with (out/'run.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  run(args,out)
def run(args,out):
 cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['ds_llm']
 if cfg['chat_model']!='deepseek-flash':raise ValueError('Expected deepseek-flash')
 auth=load(OWNER/'AUTHORIZATION.json')
 if not auth['approved'] or auth['max_new_external_calls']!=3000:raise ValueError('Budget approval missing')
 for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
  if '=' in line and not line.lstrip().startswith('#'):
   k,v=line.removeprefix('export ').split('=',1)
   if k.strip()=='DS_API_KEY':os.environ[k.strip()]=v.strip().strip('\"\'')
 body=component_generation_body(cfg.get('extra_body'),'planner');budget=int(cfg['max_tokens'])
 rows_by_dataset={}
 for ds in DATASETS:
  rows=[json.loads(line) for line in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.jsonl').read_text().splitlines()]
  assert len(rows)==1000 and len({r['id'] for r in rows})==1000
  runtime=[json.loads(line) for line in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()][:1000]
  assert [(r['id'],r['question']) for r in rows]==[(r['id'],r['question']) for r in runtime]
  rows_by_dataset[ds]=rows
 if args.preflight_only:
  print('PREFLIGHT PASS 3000 question identities; model',cfg['chat_model'],'reserved',len(list((OWNER/'external-call-ledger').glob('*.json'))),flush=True);return
 client=None;consecutive_failures=0;counts=Counter()
 try:
  for ds,rows in rows_by_dataset.items():
   try:
    for row in rows:
     qid=row['id'];q=row['question'];target=out/'items'/ds/(qid+'.json');errorpath=out/'failures'/ds/(qid+'.json')
     if target.exists():
      prior=load(target)
      if prior['id']!=qid or prior['question']!=q:raise ValueError('Per-item identity mismatch')
      if valid_array(prior.get(FIELD),q):counts['skipped']+=1;continue
     planpath=OWNER/'global-plans'/ds/(qid+'.json');reservation=OWNER/'external-call-ledger'/(ds+'-'+qid+'.json')
     try:
      source='existing_array'
      if valid_array(row.get(FIELD),q):array=row[FIELD];version='source_array'
      elif planpath.exists():
       saved=load(planpath)
       # Cached payload must identify this original question; old prompt reuse is explicit.
       messages=saved['request']['messages']
       try:original=json.loads(messages[-1]['content'])['question']
       except (ValueError,TypeError,KeyError):
        from hipporag.decomposition_prompt import decomposition_question
        original=decomposition_question(messages)
       if original!=q:raise ValueError('Cached question identity mismatch')
       if saved.get('status')!='responded':raise RuntimeError('Uncertain previous request; no resend')
       if saved['metadata'].get('finish_reason')!='stop':raise RuntimeError('Previously truncated plan; no resend')
       if saved['request'].get('model')!=cfg['chat_model']:raise ValueError('Cached model mismatch')
       array=decode(saved['raw'],q);source=str(planpath);version='reused_prior_prompt'
      else:
       if reservation.exists():raise RuntimeError('Already reserved; no resend')
       if args.reuse_only:counts['pending']+=1;continue
       request={'messages':decomposition_messages(q),'schema':SCHEMA,'budget':budget,'model':cfg['chat_model'],'endpoint':cfg['api_base'],'extra_body':body}
       (OWNER/'locks').mkdir(parents=True,exist_ok=True)
       with (OWNER/'locks/planner-budget.lock').open('a') as budget_lock:
        fcntl.flock(budget_lock,fcntl.LOCK_EX)
        if reservation.exists():raise RuntimeError('Already reserved; no resend')
        if len(list((OWNER/'external-call-ledger').glob('*.json')))>=3000:raise RuntimeError('External cap3000 exhausted')
        atomic(reservation,{'status':'started','dataset':ds,'query_id':qid,'request_sha256':digest(request),'at':now()})
        atomic(planpath,{'status':'started','request':request,'at':now()})
       if client is None:client=QuestionPlanner(cfg['chat_model'],cfg['api_base'],'DS_API_KEY',timeout=float(cfg.get('timeout',120)),extra_body=body)
       try:raw,meta=client(request['messages'],SCHEMA,budget)
       except Exception as error:
        atomic(planpath,{'status':'uncertain','request':request,'error':repr(error),'at':now()})
        atomic(reservation,{'status':'uncertain','dataset':ds,'query_id':qid,'error':repr(error),'counts_against_cap':True,'at':now()})
        raise
       atomic(planpath,{'status':'responded','request':request,'raw':raw,'metadata':meta,'at':now()})
       atomic(reservation,{'status':'responded','dataset':ds,'query_id':qid,'metadata':meta,'at':now()})
       if meta.get('finish_reason')!='stop':raise RuntimeError('Truncated new plan; no retry')
       array=decode(raw,q);source=str(planpath);version=PROMPT_VERSION;counts['new_calls']+=1
      atomic(target,{**row,FIELD:array,'decomposition_metadata':{'source':source,'prompt_version':version,'model':cfg['chat_model'],'at':now()}})
      if errorpath.exists():errorpath.unlink()
      counts['saved']+=1;consecutive_failures=0
      print('SAVED',ds,qid,version,flush=True)
     except Exception as error:
      atomic(errorpath,{'id':qid,'question':q,'error':repr(error),'at':now(),'automatic_retry':False})
      counts['failed']+=1;consecutive_failures+=1
      print('FAILED',ds,qid,repr(error),flush=True)
      if consecutive_failures>=5:raise RuntimeError('Five consecutive failures; stopping safely') from error
     if counts['saved']%25==0:export_jsonl(out,ds,rows)
   finally:export_jsonl(out,ds,rows)
 finally:
  if client is not None:client.close()
  for ds,rows in rows_by_dataset.items():export_jsonl(out,ds,rows)
  atomic(out/'run-status.json',{'at':now(),**counts,'external_reserved':len(list((OWNER/'external-call-ledger').glob('*.json')))})
if __name__=='__main__':main()
