#!/usr/bin/env python3
"""Offline score for the original-question matched control (Gold after runtime)."""
from __future__ import annotations
import argparse, collections, hashlib, json, re, statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
SHARED=ROOT/'experiment/shared'
SEALED=ROOT/'experiment/sealed/full1000-three-datasets-v1'
OUTPUT=ROOT/'experiment/experiment_results/dense-egr/original-query-matched-v1'

def norm(s):return ' '.join(re.sub(r'[^a-z0-9 ]',' ',str(s).lower()).split())
def rows(p):return [json.loads(s) for s in p.read_text().splitlines() if s.strip()]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',required=True,choices=['hotpotqa','two_wiki','musique']);a=ap.parse_args()
 ds=a.dataset;run=OUTPUT/ds/'full';manifest=json.loads((run/'run-manifest.json').read_text());assert manifest['status']=='complete' and manifest['completed']==1000
 questions=rows(SHARED/'00_1000_query'/f'{ds}.jsonl')[:1000];gold={x['id']:x for x in rows(SEALED/ds/'gold-evaluation-only.jsonl')};full={x['id']:x for p in (SEALED/ds/'runs/dense-egr/full/items').glob('*.json') for x in [json.loads(p.read_text())]}
 vals=[]
 for q in questions:
  x=json.loads((run/'items'/(hashlib.sha256(q['id'].encode()).hexdigest()+'.json')).read_text());assert x['id']==q['id'] and x['status']=='success' and x['question']==q['question'] and not x['gold_exposed_to_models'] and x['reference_rounds']==x['control_rounds'];g=gold[q['id']];pred=norm(x['answer']);answers=[norm(y) for y in g['answers']];em=any(pred==y for y in answers);f1=0
  for y in answers:
   a,b=pred.split(),y.split();common=sum((collections.Counter(a)&collections.Counter(b)).values());f1=max(f1,2*common/(len(a)+len(b)) if common else 0)
  ev={'chunk-'+hashlib.md5((e['title']+'\n'+e['text']).encode()).hexdigest() for e in g['gold_evidence']['evidence']};assert ev;k=len(set(full[q['id']]['context_ids']));assert len(x['context_ids'])==x['reference_final_k'];ids=set(list(dict.fromkeys(x['context_ids']))[:k]);protocol_failure=any(e['kind']=='protocol_failure' for e in x['events']);verification_invalid=any(e['kind']=='verification_invalid_preserve_candidate' for e in x['events']);vals.append({'id':q['id'],'em':float(em),'f1':f1,'r_match':len(ids&ev)/len(ev),'ar_match':float(ev<=ids),'matched_k':k,'protocol_failure':protocol_failure,'verification_invalid':verification_invalid,'calls':len([e for e in x['events'] if e['kind']=='joint_request'])})
 assert len(vals)==len({x['id'] for x in vals})==1000;n=len(vals)
 result={'dataset':ds,'items':n,'em':100*statistics.mean(x['em'] for x in vals),'f1':100*statistics.mean(x['f1'] for x in vals),'r_match':100*statistics.mean(x['r_match'] for x in vals),'ar_match':100*statistics.mean(x['ar_match'] for x in vals),'protocol_failure_questions':sum(x['protocol_failure'] for x in vals),'verification_invalid_questions':sum(x['verification_invalid'] for x in vals),'denominator':n,'gold_access':'offline_only_after_runtime'}
 (run/'per-item-metrics.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in vals));tmp=run/'metrics.json.tmp';tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(run/'metrics.json');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
