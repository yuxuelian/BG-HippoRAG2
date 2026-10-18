#!/usr/bin/env python3
"""Offline-only construction of Gold-blind inputs for the repaired ablation.

The enriched historical files are read only here and immediately whitelist-
projected.  Current sealed-index Native Top-30 candidates are collected with a
single dataset-local read-only HippoRAG instance so DCF and Native Top-x consume
exactly one ordered candidate sequence at runtime.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from hipporag import HippoRAG
from hipporag.qa_rescue import Passage
from runtime_projection import GOLD_DENYLIST, RUNTIME_FIELDS, project_decomposition_record, runtime_projection_fingerprint
from runner_support import load_runtime_items, parse_sealed_index_config, resolve_paths

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
SNAPSHOT=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full'

def load(path): return json.loads(Path(path).read_text(encoding='utf8'))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',choices=('hotpotqa','musique','two_wiki'),required=True);ap.add_argument('--limit',type=int,choices=(1,10,100,1000),default=1000);a=ap.parse_args()
 paths=resolve_paths(a.dataset);runtime=load_runtime_items(paths['queries'],a.limit)
 # Load exactly one read-only index for this selected dataset. No LLM call.
 cfg=parse_sealed_index_config(paths,a.dataset,OWNER/'projection-index-cache'/a.dataset)
 cfg.retrieval_top_k=30
 with HippoRAG(global_config=cfg) as rag:
  if not rag.ready_to_retrieve:rag.prepare_retrieval_objects()
  native_by_id={}
  for item in runtime:
   solution=rag.retrieve([item['question']],num_to_retrieve=30)[0]
   keys=[]
   for text in solution.docs:
    # Map immutable retrieved text to its canonical content-addressed key.
    from hipporag.utils.misc_utils import compute_mdhash_id
    key=compute_mdhash_id(text,prefix='chunk-')
    if key not in keys:keys.append(key)
   if len(keys)<20:raise ValueError(f'Native candidate snapshot too short: {item["id"]}/{len(keys)}')
   native_by_id[item['id']]=keys
 rows=[]
 for item in runtime:
  qid,q=item['id'],item['question']
  plan=project_decomposition_record(OWNER/'decomposed-questions/items'/a.dataset/f'{qid}.json',expected_id=qid,expected_question=q)
  historical={}
  for arm in ('native20-sef','dcd-all'):
   source=load(SNAPSHOT/arm/a.dataset/'results'/f'{qid}.json')
   if source.get('query_id')!=qid or source.get('question')!=q:raise ValueError(f'snapshot identity mismatch: {arm}/{qid}')
   keys=source.get('final_context_passage_keys') if arm=='native20-sef' else source.get('dense_rerank_top10_passage_keys',[])[:5]
   if not isinstance(keys,list) or not all(isinstance(key,str) and key.startswith('chunk-') for key in keys):raise ValueError(f'invalid frozen contexts: {arm}/{qid}')
   historical[arm]=list(keys)
  row={**plan,'initial_contexts':{'native_top30':native_by_id[qid],'historical_sef_accepted':historical['native20-sef'],'dense_top5':historical['dcd-all']}}
  if set(row)&GOLD_DENYLIST:raise AssertionError('Gold field reached runtime projection')
  if set(row)!=(RUNTIME_FIELDS|{'initial_contexts'}):raise AssertionError('projection schema drift')
  rows.append(row)
 target=OWNER/'runtime-projections-v2'/f'{a.dataset}-{a.limit}.jsonl';target.parent.mkdir(parents=True,exist_ok=True)
 if target.exists():raise FileExistsError(f'refusing overwrite: {target}')
 target.write_text(''.join(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n' for row in rows),encoding='utf8')
 manifest={'dataset':a.dataset,'requested':a.limit,'projection':str(target),'records':len(rows),'schema':['id','question','decomposed_questions','initial_contexts.native_top30/historical_sef_accepted/dense_top5'],'gold_access':'offline_projection_only; none_at_runtime','native_candidate_source':'same sealed-index read-only retrieval snapshot for DCF and Native Top-x','projection_sha256':runtime_projection_fingerprint([{k:v for k,v in r.items() if k in RUNTIME_FIELDS} for r in rows])}
 (target.with_suffix('.manifest.json')).write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(manifest,ensure_ascii=False))
if __name__=='__main__':main()
