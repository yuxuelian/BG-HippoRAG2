"""Formal frozen-prefix verifier ablation, offline only; explicit approval required."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from score_generic import em,f1
ROOT=Path(__file__).resolve().parents[3]
A=ROOT/'experiment/sealed/full1000-three-datasets-v1'
OUT=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022/verifier-prefix-full'

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def bootstrap(diff):
 x=np.array(diff);rng=np.random.default_rng(42)
 draws=np.concatenate([rng.choice(x,(100,len(x))).mean(1) for _ in range(100)])
 return {'delta':float(x.mean()),'ci95':np.quantile(draws,[.025,.975]).tolist(),
  'wins':int((x>0).sum()),'ties':int((x==0).sum()),'losses':int((x<0).sum()),'bootstrap':10000,'seed':42}

def branch(x):
 routed=x['metadata'].get('egr_chain_called',False);trace=x.get('trace') or {}
 checks=[e for e in trace.get('events',[]) if e.get('kind')=='answer_consistency_check']
 if not routed:
  assert not checks
  return x['answer'],x['answer'],False
 assert len(checks)==1,'routed item requires exactly one verifier boundary'
 event=checks[0];assert event['after']==x['answer']
 return event['before'],event['after'],True

def main():
 p=argparse.ArgumentParser();p.add_argument('--approval',type=Path,required=True);a=p.parse_args();approval=read(a.approval)
 assert approval.get('approved') is True and approval.get('task')=='verifier-prefix-full'
 assert approval.get('datasets')==['hotpotqa','two_wiki','musique'] and approval.get('count_per_dataset')==1000
 assert not OUT.exists(),'never overwrite formal evaluation'
 OUT.mkdir(parents=True);report={}
 for ds in approval['datasets']:
  inp=read(A/ds/'p0-repair-input.json')['rows'];gold={g['id']:g for g in map(json.loads,(A/ds/'gold-evaluation-only.jsonl').read_text().splitlines())}
  records={x['id']:(p,x) for p in (A/ds/'runs/egr/items').glob('*.json') for x in [read(p)]}
  assert len(records)==len(gold)==len(inp)==1000 and records.keys()==gold.keys()
  per=[]
  for r in inp:
   path,x=records[r['id']];before,after,routed=branch(x);g=gold[r['id']]
   row={'id':r['id'],'before':before,'after':after,'routed':routed,'context_ids':x['context_ids'],
    'before_em':em(before,g['answers']),'after_em':em(after,g['answers']),
    'before_f1':f1(before,g['answers']),'after_f1':f1(after,g['answers']),
    'source_sha256':sha(path),'new_model_calls':0,'scope':'same frozen chain, verifier boundary decision only'}
   per.append(row)
  means={k:sum(v[k] for v in per)/1000 for k in ['before_em','after_em','before_f1','after_f1']}
  ordered=sorted(per,key=lambda v:v['id']);means.update(n=1000,routed=sum(v['routed'] for v in per),
   em_paired=bootstrap([v['after_em']-v['before_em'] for v in ordered]),
   f1_paired=bootstrap([v['after_f1']-v['before_f1'] for v in ordered]),
   new_model_calls=0,evidence_difference=0,
   cost_note='verifier calls not separately attributed by all historical phase traces; no fabricated token saving',
   approval_sha256=sha(a.approval),status='complete')
  target=OUT/ds;target.mkdir();(target/'items.jsonl').write_text(''.join(json.dumps(v,ensure_ascii=False)+'\n' for v in per))
  (target/'summary.json').write_text(json.dumps(means,indent=2));report[ds]=means
 (OUT/'summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

if __name__=='__main__':main()
