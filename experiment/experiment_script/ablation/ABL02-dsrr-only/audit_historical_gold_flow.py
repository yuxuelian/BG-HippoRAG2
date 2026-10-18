#!/usr/bin/env python3
"""Read-only archived request/plan data-flow audit; no model calls."""
import json,collections
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
B=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
DENY={'answers','gold_answer','gold_evidence','official_evidence','supporting_facts','gold_chunk_ids','is_supporting','reference','gold_docs'}
def load(p):return json.loads(Path(p).read_text())
def scan(x):
 if isinstance(x,dict):return [k for k in x if k in DENY]+[k for v in x.values() for k in scan(v)]
 if isinstance(x,list):return [k for v in x for k in scan(v)]
 return []
report={}
for ds in ('hotpotqa','musique','two_wiki'):
 root=B/f'conditional-dcd-sef-direct-first-{ds}-smoke100-v1';ids=[load(p)['query_id'] for p in (root/'C000/items').glob('*.json')];issues=[];counts=collections.Counter();fields=collections.Counter();systems=set()
 for p in (root/'requests').glob('*.json'):
  payload=load(p)['payload'];counts['requests']+=1
  if scan(payload):issues.append([str(p),'Gold structured key'])
  for msg in payload['messages']:
   if msg['role']=='system':systems.add(msg['content']);continue
   try:v=json.loads(msg['content'])
   except (ValueError,TypeError):issues.append([str(p),'non-JSON user payload']);continue
   if scan(v):issues.append([str(p),'Gold key in user JSON'])
   if isinstance(v,dict):fields.update(v.keys())
 for qid in ids:
  item=load(B/f'decomposed-questions/items/{ds}/{qid}.json');saved=load(item['decomposition_metadata']['source']);req=saved['request'];text=req['messages'][-1]['content'];counts['plans']+=1
  try:question=json.loads(text)['question']
  except (ValueError,TypeError):
   marker='Original question (JSON):\n'
   if marker not in text:issues.append([qid,'unknown plan prompt']);continue
   question=json.loads(text.rsplit(marker,1)[1])
  if question!=item['question']:issues.append([qid,'plan question mismatch'])
  raw=json.loads(saved['raw'])
  if raw.get('subquestions')!=item['decomposed_questions']:issues.append([qid,'plan output mismatch'])
  if scan(req):issues.append([qid,'plan Gold keys'])
  a=load(root/f'C000/items/{qid}.json');c=load(root/f'C001/items/{qid}.json')
  if a['initial_context_ids']!=c['initial_context_ids']:issues.append([qid,'initial context mismatch'])
 report[ds]={'counts':dict(counts),'request_user_fields':dict(fields),'system_prompts':sorted(systems),'issues':issues}
output=B/'historical-gold-data-flow-audit.json';output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:{a:b for a,b in v.items() if a!='system_prompts'} for k,v in report.items()},ensure_ascii=False,indent=2))
if any(v['issues'] for v in report.values()):raise SystemExit(1)
