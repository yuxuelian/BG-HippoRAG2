#!/usr/bin/env python3
"""Offline paired net-benefit audit; no model calls or score changes."""
import json,collections
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir());B=ROOT/'experiment/experiment_results'
def load(p):return json.loads(p.read_text())
old=load(B/'semantic-metrics-v2/native5-forced-dsrr-20261018-v4-smoke-100/all-items.json');new=load(B/'semantic-metrics-v2/joint-chain-repair-R4-spans-20261018-v5-smoke-100/all-items.json');baseline={x['id']:x for x in old if x['arm']=='C000'};excluded={x['id'] for x in old+new if x['category']=='gold_conflict'}
rows=[];counts=collections.Counter();gain=loss=0.;protocol=[]
for s in new:
 id=s['id'];x=load(B/'joint-chain-repair-R4-spans-20261018-v5/smoke-100/JOINT/items'/f'{id}.json');base=load(B/'native5-forced-dsrr-20261018-v4/smoke-100/C000/items'/f'{id}.json');a=baseline[id]['semantic_score'];b=s['semantic_score'];delta=b-a
 row={'id':id,'question':x['question'],'baseline_answer':base['answer'],'jcr_answer':x['answer'],'baseline_score':a,'jcr_score':b,'delta':delta,'status':x['result']['status'],'retrievals':x['result']['rescue_rounds'],'judge_reason':s.get('reason'),'last_chain':x['result']['last_result'],'excluded':id in excluded}
 if x['result']['status']=='protocol_error':row['protocol_failure']=[e for e in x['events'] if e['kind']=='protocol_failure'][-1];protocol.append(row)
 if id not in excluded:
  counts['win' if delta>1e-9 else 'loss' if delta< -1e-9 else 'tie']+=1;gain+=max(delta,0);loss+=min(delta,0)
  counts[('both_equivalent' if a==1 and b==1 else 'rescued_to_equivalent' if a<1 and b==1 else 'damaged_from_equivalent' if a==1 and b<1 else 'neither_equivalent')]+=1
 rows.append(row)
report={'common_n':len(rows)-len(excluded),'excluded_ids':sorted(excluded),'counts':dict(counts),'positive_score_sum':gain,'negative_score_sum':loss,'net_mean':(gain+loss)/(len(rows)-len(excluded)),'rows':rows,'protocol_failures':protocol}
out=B/'joint-chain-repair-R4-spans-20261018-v5/smoke-100/net-benefit-audit.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print({k:v for k,v in report.items() if k not in ('rows','protocol_failures')})
