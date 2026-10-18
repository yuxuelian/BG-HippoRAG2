#!/usr/bin/env python3
"""Offline-only construction of Gold-blind inputs for the repaired ablation.

This script is the sole reader of enriched decomposition and historical snapshot
records.  It writes a whitelist-only JSONL projection which the runtime runner
can consume without opening either source artifact.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from runtime_projection import GOLD_DENYLIST, RUNTIME_FIELDS, project_decomposition_record, runtime_projection_fingerprint
from runner_support import load_runtime_items

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
SNAPSHOT=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full'

def load(path): return json.loads(Path(path).read_text(encoding='utf8'))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',choices=('hotpotqa','musique','two_wiki'),required=True);ap.add_argument('--limit',type=int,choices=(1,10,100,1000),default=1000);a=ap.parse_args()
 runtime=load_runtime_items(ROOT/f'experiment/shared/01_corpora/{a.dataset}/runtime.jsonl',a.limit)
 rows=[]
 for item in runtime:
  qid,q=item['id'],item['question']
  plan=project_decomposition_record(OWNER/'decomposed-questions/items'/a.dataset/f'{qid}.json',expected_id=qid,expected_question=q)
  sources={}
  for arm in ('native20','native20-sef','dcd-all'):
   # Offline source has answer/Gold-adjacent metadata; immediately whitelist.
   source=load(SNAPSHOT/arm/a.dataset/'results'/f'{qid}.json')
   if source.get('query_id')!=qid or source.get('question')!=q:raise ValueError(f'snapshot identity mismatch: {arm}/{qid}')
   keys=source.get('final_context_passage_keys') if arm!='dcd-all' else source.get('dense_rerank_top10_passage_keys',[])[:5]
   if not isinstance(keys,list) or not keys or not all(isinstance(key,str) and key.startswith('chunk-') for key in keys):raise ValueError(f'invalid frozen contexts: {arm}/{qid}')
   sources[arm]=list(keys)
  row={**plan,'initial_contexts':{'native20':sources['native20'],'native20_sef':sources['native20-sef'],'dense_top5':sources['dcd-all']}}
  if set(row)&GOLD_DENYLIST:raise AssertionError('Gold field reached runtime projection')
  if set(row)!=(RUNTIME_FIELDS|{'initial_contexts'}):raise AssertionError('projection schema drift')
  rows.append(row)
 target=OWNER/'runtime-projections'/f'{a.dataset}-{a.limit}.jsonl';target.parent.mkdir(parents=True,exist_ok=True)
 if target.exists():raise FileExistsError(f'refusing overwrite: {target}')
 target.write_text(''.join(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n' for row in rows),encoding='utf8')
 manifest={'dataset':a.dataset,'requested':a.limit,'projection':str(target),'records':len(rows),'schema':['id','question','decomposed_questions','initial_contexts'],'gold_access':'offline_projection_only; none_at_runtime','projection_sha256':runtime_projection_fingerprint([{k:v for k,v in r.items() if k in RUNTIME_FIELDS} for r in rows])}
 (target.with_suffix('.manifest.json')).write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(manifest,ensure_ascii=False))
if __name__=='__main__':main()
