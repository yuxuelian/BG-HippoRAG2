#!/usr/bin/env python3
"""Offline-only paired audit for the final conditional component smoke-100."""
from __future__ import annotations
import hashlib,json,math,random
from pathlib import Path
from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
DATASETS=('hotpotqa','musique','two_wiki')
ARMS=('C000','C001','C100','C101','C010','C011','C110','C111','NTX010','NTX110')
def load(p):return json.loads(Path(p).read_text(encoding='utf8'))
def mean(xs):return sum(xs)/len(xs)
def bootstrap(delta,seed=20261017,n=10000):
 delta=[float(x) for x in delta]
 r=random.Random(seed);m=len(delta);samples=[]
 for _ in range(n):samples.append(sum(delta[r.randrange(m)] for _ in range(m))/m)
 samples.sort();return {'mean':mean(delta),'ci95':[samples[int(.025*n)],samples[int(.975*n)-1]],'p_nonpositive':sum(x<=0 for x in samples)/n}
def sign_test(delta):
 delta=[float(x) for x in delta]
 pos=sum(x>0 for x in delta);neg=sum(x<0 for x in delta);n=pos+neg
 if not n:return {'wins':pos,'losses':neg,'ties':len(delta),'two_sided_p':1.0}
 tail=sum(math.comb(n,k) for k in range(0,min(pos,neg)+1))/2**n
 return {'wins':pos,'losses':neg,'ties':len(delta)-n,'two_sided_p':min(1.,2*tail)}
def main():
 audit={'experiment':'conditional-dcd-sef-direct-first-smoke100-v1','bootstrap_seed':20261017,'replicates':10000,'datasets':{}}
 for ds in DATASETS:
  out=OWNER/f'conditional-dcd-sef-direct-first-{ds}-smoke100-v1'
  summary=load(out/'summary-100.json');ids=[p.stem for p in (out/'C000/items').glob('*.json')]
  if len(ids)!=100 or len(set(ids))!=100:raise ValueError(ds+' item accounting')
  gold={}
  for r in map(json.loads,(ROOT/f'experiment/shared/00_1000_query/{ds}.jsonl').read_text(encoding='utf8').splitlines()):
   x=r.get('answers',r.get('answer'));gold[r['id']]=x if isinstance(x,list) else [x]
  rows={arm:[load(out/arm/'items'/f'{qid}.json') for qid in ids] for arm in ARMS}
  if any(any(x['query_id']!=qid for x,qid in zip(values,ids)) for values in rows.values()):raise ValueError(ds+' order mismatch')
  per={}
  for arm,values in rows.items():
   pred=[x['answer'] for x in values];refs=[gold[x['query_id']] for x in values]
   em=QAExactMatch().calculate_metric_scores(refs,pred)[1];f1=QAF1Score().calculate_metric_scores(refs,pred)[1]
   per[arm]={'em':[x['ExactMatch'] for x in em],'f1':[x['F1'] for x in f1]}
  def compare(a,b):
   answer={}
   for metric in ('em','f1'):
    delta=[x-y for x,y in zip(per[a][metric],per[b][metric])]
    answer[metric]={'delta':bootstrap(delta),'sign':sign_test(delta)}
   return answer
  # Component increments and factorial interaction, calculated on identical IDs.
  comparisons={
   'DSRR_on_vs_off_native':compare('C001','C000'),
   'DCD_on_vs_off_without_dsrr':compare('C100','C000'),
   'SEF_on_vs_off_without_dsrr':compare('C010','C000'),
   'full_vs_baseline':compare('C111','C000'),
   'full_vs_native_top_x':compare('C111','C110' if False else 'NTX110'),
   'full_dsrr_increment_given_dcd_sef':compare('C111','C110'),
   'dcd_increment_given_dsrr':compare('C101','C001'),
   'sef_increment_given_dsrr':compare('C011','C001'),
  }
  # Average main effects across the four paired cells with the other bits fixed.
  effects={}
  for label,pairs in {'DCD':(('C100','C000'),('C101','C001'),('C110','C010'),('C111','C011')),
                      'SEF':(('C010','C000'),('C011','C001'),('C110','C100'),('C111','C101')),
                      'DSRR':(('C001','C000'),('C101','C100'),('C011','C010'),('C111','C110'))}.items():
   effects[label]={}
   for metric in ('em','f1'):
    delta=[mean([per[a][metric][i]-per[b][metric][i] for a,b in pairs]) for i in range(100)]
    effects[label][metric]={'delta':bootstrap(delta),'sign':sign_test(delta)}
  audit['datasets'][ds]={'summary':summary,'comparisons':comparisons,'factorial_main_effects':effects,
                         'item_accounting':{'requested':100,'unique_completed':len(ids),'failed':0,'duplicates':0}}
 target=OWNER/'conditional-dcd-sef-direct-first-audit-smoke100-v1.json';target.write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(target)
if __name__=='__main__':main()
