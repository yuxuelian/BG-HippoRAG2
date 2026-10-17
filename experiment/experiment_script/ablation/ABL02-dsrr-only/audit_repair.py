#!/usr/bin/env python3
"""Offline working-context, usage, plan-risk and DCD/SEF provenance audit."""
import hashlib,json
from collections import Counter
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
def load(p):return json.loads(p.read_text())
def main():
 from hipporag.decomposition_audit import audit_plan
 out=OWNER/'repair-audits';out.mkdir(exist_ok=True)
 gold={}
 for x in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl').read_text().splitlines()):
  g=x.get('gold_evidence') or x['official_evidence'];gold[x['id']]={'chunk-'+hashlib.md5((e['title']+'\n'+e['text']).encode()).hexdigest() for e in g['evidence']}
 report={'working_context':{},'component_evidence_changes':{},'plan_review_samples':{}}
 r=OWNER/'line-protocol-repair-v7'
 for arm in ('lines_direct','lines_chain_repaired'):
  values=[]
  for p in (r/arm/'items').glob('*.json'):
   x=load(p);g=gold[x['query_id']];events=[e for e in x['events'] if e['kind']=='working_context']
   keys=set(events[-1]['passage_ids']) if events else set(x['context_ids'])
   values.append({'id':x['query_id'],'er':len(keys&g)/len(g),'fcr':int(g<=keys),'contexts_fitted':sum(e['kind']=='context_fit' for e in x['events'])})
  report['working_context'][arm]={'n':len(values),'er':sum(x['er'] for x in values)/len(values),'fcr':sum(x['fcr'] for x in values)/len(values),'per_item':values}
 requests=[load(p) for p in (r/'requests').glob('*.json')]
 report['http_usage']={'requests':len(requests),'status':dict(Counter(x['status'] for x in requests)),
   'usage':{k:sum(x.get('response',{}).get('usage',{}).get(k,0) for x in requests) for k in ('prompt_tokens','completion_tokens','total_tokens')},
   'generation_wall_seconds_sum':sum(x.get('seconds',0) for x in requests),'new_http_requests':sum(not x.get('reused_from') for x in requests),'reused_http_responses':sum(bool(x.get('reused_from')) for x in requests),'scope':'unique logical payloads, explicitly split reused vs new; excludes tokenization; wall sum includes reused original timing, not current elapsed'}
 old=OWNER/'old-dsrr-full/hotpotqa'
 for a,b in [('C001','C101'),('C001','C011'),('C101','C111')]:
  changes=[]
  for p in sorted((old/a/'items').glob('*.json')):
   x=load(p);y=load(old/b/'items'/p.name);g=gold[x['query_id']];xs={p['id'] for p in x['initial_context']};ys={p['id'] for p in y['initial_context']}
   added=(ys-xs)&g;lost=(xs-ys)&g
   if added or lost:changes.append({'id':x['query_id'],'question':x['question'],'added_gold':sorted(added),'lost_gold':sorted(lost),
      'lost_was_sef_removed':bool(lost) and lost<=set(y['initial_selection']['removed_ids']),
      'a_answer':x['result']['answer'],'b_answer':y['result']['answer']})
  report['component_evidence_changes'][a+'->'+b]=changes
 for ds in ('hotpotqa','two_wiki','musique'):
  samples=[]
  for p in sorted((OWNER/'decomposed-questions/items'/ds).glob('*.json')):
   x=load(p);flags=audit_plan(x['question'],x['decomposed_questions'])
   if flags and len(samples)<10:samples.append({'id':x['id'],'question':x['question'],'subquestions':x['decomposed_questions'],'heuristic_flags':flags})
  report['plan_review_samples'][ds]=samples
 (out/'repair-regression-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({k:v for k,v in report.items() if k not in ('component_evidence_changes','plan_review_samples','working_context')},indent=2))
if __name__=='__main__':main()
