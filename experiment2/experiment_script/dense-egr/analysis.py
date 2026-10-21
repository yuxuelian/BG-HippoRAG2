"""Deterministic offline table aggregation from finalized per-item records.
No model or judge calls. Gold is admitted only here after runtime finalization.
"""
import argparse,json,statistics
from pathlib import Path
from common import OUTPUT,atomic

def aggregate(records):
 assert records
 ids=[r['id'] for r in records];assert len(ids)==len(set(ids)),'duplicate ID'
 for r in records:
  assert 0<=r['em']<=1
  if 'semantic_score' in r:assert 0<=r['semantic_score']<=1
  if 'token_f1' in r:assert 0<=r['token_f1']<=1
  assert r['gold_context_ids'],'empty official evidence cannot count as full coverage'
 def mean(xs):return statistics.mean(xs) if xs else None
 groups={}
 for full in [True,False]:
  subset=[r for r in records if (set(r['gold_context_ids'])<=set(r['initial_context_ids']))==full]
  transitions=[r for r in subset if not full and set(r['gold_context_ids'])<=set(r['context_ids'])]
  groups['initial_complete' if full else 'initial_incomplete']={'n':len(subset),'em':mean([r['em'] for r in subset]),'semantic':mean([r['semantic_score'] for r in subset]) if all('semantic_score' in r for r in subset) else None,'f1':mean([r['token_f1'] for r in subset]) if all('token_f1' in r for r in subset) else None,'wrong_rate':mean([1-r['em'] for r in subset]),'final_fcr':mean([int(set(r['gold_context_ids'])<=set(r['context_ids'])) for r in subset]),'bridge_completed':len(transitions),'transition_em':mean([r['em'] for r in transitions])}
 summary={'n':len(records),'em':mean([r['em'] for r in records]),'semantic':mean([r['semantic_score'] for r in records]) if all('semantic_score' in r for r in records) else None,'f1':mean([r['token_f1'] for r in records]) if all('token_f1' in r for r in records) else None,'initial_fcr':mean([int(set(r['gold_context_ids'])<=set(r['initial_context_ids'])) for r in records]),'final_fcr':mean([int(set(r['gold_context_ids'])<=set(r['context_ids'])) for r in records]),'initial_recall':mean([len(set(r['gold_context_ids'])&set(r['initial_context_ids']))/len(set(r['gold_context_ids'])) for r in records]),'final_recall':mean([len(set(r['gold_context_ids'])&set(r['context_ids']))/len(set(r['gold_context_ids'])) for r in records]),'strata':groups}
 # Usage absent is unknown, never 0.
 if all(all(k in r for k in ['prompt_tokens','completion_tokens','calls','elapsed_seconds','routed']) for r in records):
  times=sorted(r['elapsed_seconds'] for r in records)
  summary['resources']={k:sum(r[k] for r in records) for k in ['prompt_tokens','completion_tokens','calls']};summary['resources'].update(routing_rate=mean([int(r['routed']) for r in records]),p50_seconds=statistics.median(times),p95_seconds=times[min(len(times)-1,int(.95*len(times)))])
 else:summary['resources']={'status':'incomplete_usage'}
 return summary

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--records',type=Path,required=True);p.add_argument('--experiment',choices=['main','ablation','coverage','sufficiency','reasoning','sensitivity','resources'],required=True);p.add_argument('--name',required=True);a=p.parse_args()
 rows=[json.loads(x) for x in a.records.read_text().splitlines() if x.strip()];groups={}
 for r in rows:
  assert r['dataset'] in ['hotpotqa','two_wiki','musique']
  if a.experiment=='ablation':assert r['dataset']=='hotpotqa','ablation scope is HotpotQA only'
  key=(r['dataset'],r['condition']);groups.setdefault(key,[]).append(r)
 result={dataset+'/'+condition:aggregate(rs) for (dataset,condition),rs in groups.items()}
 out=OUTPUT/'analysis'/a.name/(a.experiment+'.json');out.resolve().relative_to(OUTPUT.resolve());assert not out.exists();atomic(out,result);print(out)
if __name__=='__main__':main()
