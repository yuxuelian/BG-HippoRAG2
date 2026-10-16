#!/usr/bin/env python3
"""Three cached plans, at most six external calls, no QA calls."""
import json,os
from pathlib import Path
import yaml
from hipporag.question_planner import QuestionPlanner
from hipporag.plan_review import review_request,repair_request,accepted,validate
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 if OWNER.name!='DP04-review':raise ValueError('Owned script')
 cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['ds_llm']
 for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
  if line.strip() and not line.lstrip().startswith('#') and '=' in line:
   k,v=line.removeprefix('export ').split('=',1)
   if k.strip()=='DS_API_KEY':os.environ[k.strip()]=v.strip().strip('\"\'')
 p=QuestionPlanner(cfg['chat_model'],cfg['api_base'],'DS_API_KEY',timeout=float(cfg.get('timeout',120)))
 def call(ds,kind,question,plan,review=None):
  messages,schema=review_request(question,plan) if kind=='review' else repair_request(question,plan,review)
  request={'messages':messages,'schema':schema,'purpose':kind,'budget':800,'thinking':False,'model':cfg['chat_model'],'endpoint':cfg['api_base']};path=OWNER/'requests'/f'{ds}-{kind}.json'
  if path.exists():
   r=load(path)
   if r.get('status')!='responded' or r['request']!=request:raise ValueError('Uncertain/incompatible prior request')
  else:
   if len(list((OWNER/'requests').glob('*.json')))>=6:raise ValueError('six-call budget exhausted')
   atomic(path,{'status':'started','request':request})
   raw,meta=p.structured(messages,schema,800,kind);r={'status':'responded','request':request,'raw':raw,'metadata':meta};atomic(path,r)
  if r['metadata']['finish_reason']!='stop':raise ValueError('Review or repair truncated')
  return json.loads(r['raw'])
 try:
  for ds in ('hotpotqa','two_wiki','musique'):
   source=ROOT/'experiment/experiment_results/diagnosis/DP03-ds'/ds
   item=load(next((source/'items').glob('*.json')));question=item['question'];plan=load(next((source/'planner-requests').glob('*.json')))
   original=json.loads(plan['raw']);assert validate(original)
   review=call(ds,'review',question,original);ok=accepted(review);updated=original
   if not ok:
    updated=call(ds,'repair',question,original,review)
    if not validate(updated):raise ValueError('Invalid repair structure')
   result={'question':question,'source_plan':original,'review':review,'review_accepted':ok,'final_plan':updated,'repaired':not ok,'requires_semantic_audit':True}
   atomic(OWNER/'items'/f'{ds}.json',result);print(ds,json.dumps(result,ensure_ascii=False),flush=True)
 finally:p.close()
 rows=[load(f) for f in (OWNER/'requests').glob('*.json')];usage={k:sum(r['metadata'][k] for r in rows) for k in ('prompt_tokens','completion_tokens','total_tokens')}
 atomic(OWNER/'summary.json',{'n':3,'calls':len(rows),'usage':usage,'qa_calls':0,'effective_thinking':False});print('calls/usage',len(rows),usage)
if __name__=='__main__':main()
