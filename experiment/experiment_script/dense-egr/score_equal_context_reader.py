#!/usr/bin/env python3
"""Post-runtime Gold scorer for the equal-context unified reader."""
from __future__ import annotations
import argparse, collections, hashlib, json, re, statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
EXP=ROOT/'experiment';SEALED=EXP/'sealed/full1000-three-datasets-v1';OUTPUT=EXP/'experiment_results/dense-egr/equal-context-reader-v1';METHODS=('HippoRAG2-Match','PropRAG','SDRAG','S2G-RAG','BG-HippoRAG2')

def norm(s):return ' '.join(re.sub(r'[^a-z0-9 ]',' ',str(s).lower()).split())
def rows(p):return [json.loads(s) for s in p.read_text().splitlines() if s.strip()]
def gold_id(e):return 'chunk-'+hashlib.md5((e['title']+'\n'+e['text']).encode()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',required=True);ap.add_argument('--stage',default='full');a=ap.parse_args();ds=a.dataset
 gold={x['id']:x for x in rows(SEALED/ds/'gold-evaluation-only.jsonl')};assert len(gold)==1000
 out=OUTPUT/a.stage/ds
 for method in METHODS:
  run=out/method;items=[json.loads(f.read_text()) for f in (run/'items').glob('*.json')];assert len(items)==1000 and len({x['id'] for x in items})==1000 and {x['id'] for x in items}==set(gold)
  vals=[]
  for x in items:
   assert x['status']=='success' and not x['gold_exposed_to_models'];g=gold[x['id']];pred=norm(x['answer']);answers=[norm(y) for y in g['answers']];em=any(pred==y for y in answers);f1=0
   for y in answers:
    p,q=pred.split(),y.split();common=sum((collections.Counter(p)&collections.Counter(q)).values());f1=max(f1,2*common/(len(p)+len(q)) if common else 0)
   ev={gold_id(e) for e in g['gold_evidence']['evidence']};assert ev;ctx=set(x['evidence_ids']);vals.append({'id':x['id'],'em':float(em),'f1':f1,'r_match':len(ctx&ev)/len(ev),'ar_match':float(ev<=ctx),'matched_k':x['matched_k'],'actual_contexts':x['actual_contexts'],'prompt_tokens':x['usage']['prompt_tokens'],'completion_tokens':x['usage']['completion_tokens'],'calls':1})
  result={'dataset':ds,'method':method,'items':len(vals),'denominator':len(vals),'em':100*statistics.mean(x['em'] for x in vals),'f1':100*statistics.mean(x['f1'] for x in vals),'r_match':100*statistics.mean(x['r_match'] for x in vals),'ar_match':100*statistics.mean(x['ar_match'] for x in vals),'matched_k_mean':statistics.mean(x['matched_k'] for x in vals),'actual_contexts_mean':statistics.mean(x['actual_contexts'] for x in vals),'shortfall_items':sum(x['actual_contexts']<x['matched_k'] for x in vals),'calls':sum(x['calls'] for x in vals),'prompt_tokens':sum(x['prompt_tokens'] for x in vals),'completion_tokens':sum(x['completion_tokens'] for x in vals),'gold_access':'offline_only_after_runtime'}
  (run/'per-item-metrics.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in vals));tmp=run/'metrics.json.tmp';tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(run/'metrics.json');print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
