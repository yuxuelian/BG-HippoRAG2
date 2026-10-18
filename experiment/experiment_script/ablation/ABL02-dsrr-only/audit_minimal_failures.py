#!/usr/bin/env python3
"""Offline EM failure decomposition, preserving original scores."""
import json,hashlib,collections
from pathlib import Path
from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OUT=ROOT/'experiment/experiment_results/minimal-answer-three-way-dsrr-20261018-v1/smoke-100'
gold={r['id']:r for r in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl').read_text().splitlines())}
rows=[]
for p in (OUT/'C000/items').glob('*.json'):
 x=json.loads(p.read_text());g=gold[x['query_id']];refs=g['answers']
 if QAExactMatch().calculate_metric_scores([refs],[x['answer']])[0]['ExactMatch']:continue
 evidence=g['gold_evidence']['evidence'];keys={'chunk-'+hashlib.md5((v['title']+'\n'+v['text']).encode()).hexdigest() for v in evidence}
 requests=[json.loads(Path(c['request']).read_text()) for c in x['calls']];text='\n'.join(msg['content'] for req in requests for msg in req['payload']['messages'])
 visible=[v['title'] for v in evidence if json.dumps(v['title']+'\n'+v['text'],ensure_ascii=False)[1:-1] in text]
 missing=[v['title'] for v in evidence if 'chunk-'+hashlib.md5((v['title']+'\n'+v['text']).encode()).hexdigest() not in x['context_ids']]
 rows.append({'id':x['query_id'],'question':x['question'],'gold':refs,'prediction':x['answer'],'f1':float(QAF1Score().calculate_metric_scores([refs],[x['answer']])[0]['F1']),'full_official_evidence':keys<=set(x['context_ids']),'official_evidence_visible_in_requests':len(visible)==len(evidence),'missing_titles':missing,'visible_titles':visible,'evidence':evidence,'direct_first_answer':json.loads((OUT/'C001/items'/p.name).read_text())['answer'],'forced_answer':json.loads((OUT/'FORCED/items'/p.name).read_text())['answer']})
report={'em_failures':len(rows),'full_evidence':sum(x['full_official_evidence'] for x in rows),'all_evidence_visible':sum(x['official_evidence_visible_in_requests'] for x in rows),'incomplete_evidence':sum(not x['full_official_evidence'] for x in rows),'rows':rows}
(OUT/'direct-40-failure-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print({k:v for k,v in report.items() if k!='rows'})
