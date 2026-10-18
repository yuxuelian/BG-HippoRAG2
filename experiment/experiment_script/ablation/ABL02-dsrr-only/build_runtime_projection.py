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
import httpx
import yaml
from hipporag import HippoRAG
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.thinking_config import component_generation_body
from hipporag.utils.config_utils import BaseConfig
from runtime_projection import GOLD_DENYLIST, RUNTIME_FIELDS, project_decomposition_record, runtime_projection_fingerprint
from runner_support import load_runtime_items, parse_sealed_index_config, resolve_paths

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
SNAPSHOT=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full'

def load(path): return json.loads(Path(path).read_text(encoding='utf8'))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',choices=('hotpotqa','musique','two_wiki'),required=True);ap.add_argument('--limit',type=int,choices=(1,10,100,1000),default=1000);a=ap.parse_args()
 paths=resolve_paths(a.dataset);runtime=load_runtime_items(paths['queries'],a.limit)
 model=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text(encoding='utf8'))['model']['generate_llm']
 body=component_generation_body(model['extra_body'],'QA')
 if model['chat_model']!='Qwen3.5-9B-AWQ-4bit' or not model['api_base'].startswith('http://127.0.0.1:') or body['enable_thinking']:raise ValueError('Expected configured local non-thinking Qwen')
 with httpx.Client(timeout=15,follow_redirects=False) as client:
  response=client.get(model['api_base'].rstrip('/')+'/models');response.raise_for_status()
  if model['chat_model'] not in [item['id'] for item in response.json()['data']]:raise ValueError('Qwen fact-rerank endpoint identity mismatch')
 # One dataset-local read-only index. Bind fact-rerank explicitly to the live
 # Qwen identity; failure is fatal instead of falling through to dense fallback.
 cfg=parse_sealed_index_config(paths,a.dataset,OWNER/'projection-index-cache-v3'/a.dataset)
 # Keep the sealed producer identity through construction so HippoRAG opens
 # existing artifacts rather than creating an alternate tree in the shared root.
 # The query-time rerank callback is replaced with the verified Qwen client below.
 cfg.retrieval_top_k=30;cfg.llm_extra_body=body
 with HippoRAG(global_config=cfg) as rag:
  if not rag.ready_to_retrieve:rag.prepare_retrieval_objects()
  runtime_llm=CacheOpenAI.from_experiment_config(BaseConfig(llm_name=model['chat_model'],llm_base_url=model['api_base'],temperature=0,max_new_tokens=int(model['max_tokens']),max_retry_attempts=0,llm_extra_body=body,llm_cache_dir=str(OWNER/'projection-index-cache-v3'/a.dataset)))
  rag.qa_llm=runtime_llm;rag.extraction_llm=runtime_llm
  if rag.rerank_filter is None:raise RuntimeError('Fact rerank filter unavailable')
  rag.rerank_filter.llm_infer_fn=runtime_llm.infer
  native_by_id={}
  try:
   for item in runtime:
    solution=rag.retrieve([item['question']],num_to_retrieve=30)[0]
    keys=[]
    for text in solution.docs:
     from hipporag.utils.misc_utils import compute_mdhash_id
     key=compute_mdhash_id(text,prefix='chunk-')
     if key not in keys:keys.append(key)
    if len(keys)<20:raise ValueError(f'Native candidate snapshot too short: {item["id"]}/{len(keys)}')
    native_by_id[item['id']]=keys
  finally:
   runtime_llm.close()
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
 target=OWNER/'runtime-projections-v3'/f'{a.dataset}-{a.limit}.jsonl';target.parent.mkdir(parents=True,exist_ok=True)
 if target.exists():raise FileExistsError(f'refusing overwrite: {target}')
 target.write_text(''.join(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n' for row in rows),encoding='utf8')
 manifest={'dataset':a.dataset,'requested':a.limit,'projection':str(target),'records':len(rows),'schema':['id','question','decomposed_questions','initial_contexts.native_top30/historical_sef_accepted/dense_top5'],'gold_access':'offline_projection_only; none_at_runtime','native_candidate_source':'same sealed-index graph-native snapshot for DCF and Native Top-x','fact_rerank_model':model['chat_model'],'fact_rerank_endpoint':model['api_base'],'fact_rerank_fallback':'forbidden','projection_sha256':runtime_projection_fingerprint([{k:v for k,v in r.items() if k in RUNTIME_FIELDS} for r in rows])}
 (target.with_suffix('.manifest.json')).write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(manifest,ensure_ascii=False))
if __name__=='__main__':main()
