#!/usr/bin/env python3
"""Three protected-SEF arms per dataset, direct full, offline pairwise tests."""
import json,os,sys,subprocess,itertools
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
from scipy.stats import wilcoxon,binomtest
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def load(p):return json.loads(p.read_text())
def atomic(p,d):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n');t.replace(p)
def main():
 owner=ROOT/'experiment/experiment_results/sef-protected-comparison-full-01'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Owner copy only')
 fd=os.open(owner/'controller.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
 state={'status':'running','pid':os.getpid(),'completed':[],'started_at':datetime.now(timezone.utc).isoformat()};atomic(owner/'status.json',state)
 arms=('native-dense-sef','native-at-xN','dcd-dense-sef');datasets=('hotpotqa','two_wiki','musique')
 try:
  for ds in datasets:
   for arm in arms:
    state['current']=ds+'/'+arm;atomic(owner/'status.json',state)
    target=owner/ds/arm/'summary-1000.json'
    if not target.exists():
     with (owner/'logs'/f'{ds}-{arm}.log').open('a') as log:
      r=subprocess.run([sys.executable,'-u',str(owner/'scripts/14_run_protected_comparison_arm.py'),'--dataset',ds,'--arm',arm,'--workers','5','--execute'],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=log,stderr=subprocess.STDOUT)
     if r.returncode:raise RuntimeError('Arm failed; inspect log')
    s=load(target)
    rows=[load(p) for p in (target.parent/'items').glob('*.json')]
    if s['n']!=1000 or len(rows)!=1000 or len({r['query_id'] for r in rows})!=1000 or any(r['status']!='success' for r in rows):raise ValueError('Full item accounting mismatch')
    state['completed'].append(ds+'/'+arm);atomic(owner/'status.json',state)
  state['status']='offline_pairwise_statistics';atomic(owner/'status.json',state)
  results={}
  for aa,bb in itertools.combinations(arms,2):
   key=aa+' minus '+bb;results[key]={}
   for ds in datasets:
    aroot=owner/ds/aa;broot=owner/ds/bb
    a={r['id']:r for r in load(aroot/'summary-1000.json')['per_item']};b={r['id']:r for r in load(broot/'summary-1000.json')['per_item']}
    if set(a)!=set(b) or len(a)!=1000:raise ValueError('Paired identity error')
    if (aa,bb)==('native-dense-sef','native-at-xN'):
     for q in a:
      x=load(aroot/'items'/f'{q}.json');y=load(broot/'items'/f'{q}.json')
      if len(x['keys'])!=len(y['keys']) or y['keys']!=x['pool'][:len(x['keys'])]:raise ValueError('Equal count mismatch')
    metrics={}
    for m in ('em','f1','fcr'):
     ids=sorted(a);x=np.array([a[q][m] for q in ids]);y=np.array([b[q][m] for q in ids]);d=x-y
     rng=np.random.default_rng(42);means=np.concatenate([d[rng.integers(0,1000,(100,1000))].mean(axis=1) for _ in range(100)])
     if m=='f1':p=float(wilcoxon(d,alternative='two-sided',zero_method='wilcox').pvalue) if np.any(d) else 1.
     else:
      n01=int(((x==0)&(y==1)).sum());n10=int(((x==1)&(y==0)).sum());p=float(binomtest(n01,n01+n10,.5).pvalue) if n01+n10 else 1.
     metrics[m]={'a':float(x.mean()),'b':float(y.mean()),'delta_pp':100*float(d.mean()),'ci95_pp':(100*np.quantile(means,[.025,.975])).tolist(),'p':p,'improved':int((d>0).sum()),'regressed':int((d<0).sum()),'tied':int((d==0).sum())}
    results[key][ds]=metrics
  # Conservative correction across ALL 3 pairs x 3 datasets per outcome.
  for m in ('em','f1','fcr'):
   records=[results[k][ds][m] for k in results for ds in datasets];order=sorted(records,key=lambda r:r['p']);prev=0.
   for i,r in enumerate(order):prev=max(prev,min(1.,(len(records)-i)*r['p']));r['p_holm_9']=prev
   # Also report pair-specific 3-dataset correction for compatibility, not selective reporting.
   for k in results:
    order=sorted([results[k][ds][m] for ds in datasets],key=lambda r:r['p']);prev=0.
    for i,r in enumerate(order):prev=max(prev,min(1.,(3-i)*r['p']));r['p_holm_3']=prev
  atomic(owner/'pairwise-statistics.json',{'primary_family':'all 9 pair-dataset tests per metric; pair-specific Holm3 secondary','bootstrap_samples':10000,'seed':42,'results':results})
  state.update(status='all_complete_awaiting_audit',finished_at=datetime.now(timezone.utc).isoformat());atomic(owner/'status.json',state)
 except Exception as e:
  state.update(status='protocol_failure',error=repr(e));atomic(owner/'status.json',state);raise
 finally:(owner/'controller.lock').unlink(missing_ok=True)
if __name__=='__main__':main()
