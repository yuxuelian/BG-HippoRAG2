#!/usr/bin/env python3
"""Offline provenance audit; no model calls and no Gold inputs."""
import json
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
BASE=ROOT/'experiment/experiment_results'
PROJECTION=BASE/'ablation/ABL02-dsrr-only/runtime-projections-v3/hotpotqa-100.jsonl'
SOURCE=BASE/'dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full/dcd-all/hotpotqa/results'
OUT=BASE/'dcd-native15-append-20261018-v2/dense-definition-audit.json'
rows=[]
for line in PROJECTION.read_text().splitlines():
 r=json.loads(line);s=json.loads((SOURCE/f'{r["id"]}.json').read_text());raw=s['dense_candidate_top30_passage_keys'];rr=s['dense_rerank_top10_passage_keys'];scores=s['dense_candidate_top30_scores'];meta=s['rerank']['dense_reranker_usage']['metadata']
 checks={'same_query':r['question']==s['question'],'unique_raw30':len(raw)==len(set(raw))==30,'descending_scores30':len(scores)==30 and all(a>=b for a,b in zip(scores,scores[1:])),'unique_rerank10':len(rr)==len(set(rr))==10,'rerank_subset_raw30':set(rr)<=set(raw),'projection_exact_rerank_top5':r['initial_contexts']['dense_top5']==rr[:5],'reranker_http_success':meta.get('status_code')==200 and meta.get('model')=='bge-reranker-v2-m3'}
 rows.append({'id':r['id'],'checks':checks,'source':str(SOURCE/f'{r["id"]}.json'),'overlap_with_native15':len(set(rr[:5])&set(r['initial_contexts']['native_top30'][:15]))})
report={'checked':len(rows),'all_passed':all(all(x['checks'].values()) for x in rows),'overlap':sum(x['overlap_with_native15'] for x in rows),'model_calls':0,'limitation':'Historical service returned top10 of the same 30 candidates; experiment consumes ordered prefix5. Raw HTTP ranking response not retained in this source. Not a live independent re-retrieval.','rows':rows}
OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='rows'},ensure_ascii=False,indent=2))
if not report['all_passed'] or len(rows)!=100:raise SystemExit(1)
