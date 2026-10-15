#!/usr/bin/env python3
"""v5: dataset-serial protected full sensitivity, eight query workers, no model load."""
import json,os,sys,subprocess
from pathlib import Path
from datetime import datetime,timezone
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
GRIDS={'dense':[0.,.003,.009,.03,.06,.1,.2,.4,.6,.8,.9,.95,.98,.99,.995,.999,1.],
       'random':[0.,.2,.569,.85,.9,.95,.98,.99,.995,.999,1.]}
LOW={'dense':[.001,.0003,.0001,.00003,.00001],'random':[.1,.03,.01,.003,.001,.0003,.0001,.00003,.00001]}
def load(p):return json.loads(p.read_text())
def save(p,d):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 owner=ROOT/'experiment/experiment_results/v5'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Owned v5 copy only')
 fd=os.open(owner/'controller.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
 state={'version':'v5','status':'running','pid':os.getpid(),'completed':[],'workers':8,'started_at':datetime.now(timezone.utc).isoformat()};save(owner/'status.json',state)
 def run(ds,family,tau):
  state['current']={'dataset':ds,'family':family,'tau':tau};save(owner/'status.json',state)
  folder=owner/ds/f'{family}-tau-{tau:.6f}';target=folder/'summary-1000.json'
  if not target.exists():
   with (owner/'logs'/f'{ds}-{family}-{tau:.6f}.log').open('a') as f:
    p=subprocess.run([sys.executable,'-u',str(owner/'scripts/21_run_protected_threshold_arm.py'),'--run-id','v5','--dataset',ds,'--arm','native-boundary','--family',family,'--tau',str(tau),'--workers','8','--execute'],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=f,stderr=subprocess.STDOUT)
   if p.returncode:raise RuntimeError('v5 threshold failed; inspect log; successes preserved')
  s=load(target);rows=[load(p) for p in (folder/'items').glob('*.json')]
  if len(rows)!=1000 or len({r['query_id'] for r in rows})!=1000 or s['n']!=1000 or any(r['status']!='success' or not set(r['pool'][:5])<=set(r['keys']) for r in rows):raise ValueError('Full/protection invariant')
  for p in list((folder/'requests').glob('*.json'))+list((folder/'recovery-requests').glob('*.json')):
   d=load(p)
   if d.get('status')!='responded' or d.get('http_status')!=200:raise ValueError('Request closure error')
  state['completed'].append(f'{ds}/{family}/{tau:g}');save(owner/'status.json',state)
  return {'tau':tau,'f1':s['f1'],'avg_context':s['avg_context'],'summary':str(target)}
 try:
  for ds in ('hotpotqa','two_wiki','musique'):
   for family in ('dense','random'):
    curve=[];base=None
    for tau in GRIDS[family]:
     c=run(ds,family,tau);curve.append(c)
     if base is None:base=c['f1']
     if base<=0:raise ValueError('Zero baseline F1')
     if tau>0 and c['f1']<=.98*base:break
    positives=[c for c in curve if c['tau']>0 and c['f1']>.98*base]
    if not positives:
     for tau in LOW[family]:
      c=run(ds,family,tau);curve.append(c)
      if c['f1']>.98*base:break
    ordered=sorted(curve,key=lambda c:c['tau']);eligible=[c for c in ordered if c['tau']>0 and c['f1']>.98*base]
    hit=next((c for c in ordered if c['tau']>0 and c['f1']<=.98*base),None)
    compromise=min(eligible,key=lambda c:(c['avg_context'],-c['tau'])) if eligible else None
    report={'version':'v5','dataset':ds,'family':family,'protection':{'native_keep_top_k':5,'dense_keep_top_k':5},'baseline_f1':base,'curve':ordered,
     'compromise':compromise,'first_observed_crossing':hit,'no_parameter_selection':True,
     'status':'boundary_found' if hit else 'threshold_domain_exhausted_without_2pct_drop'}
    save(owner/'sensitivity'/ds/f'{family}.json',report)
  save(owner/'sensitivity/full-summary.json',{'version':'v5','groups':[load(owner/'sensitivity'/ds/f'{f}.json') for ds in ('hotpotqa','two_wiki','musique') for f in ('dense','random')]})
  state.update(status='all_v5_sensitivity_complete_awaiting_audit',finished_at=datetime.now(timezone.utc).isoformat());save(owner/'status.json',state)
 except Exception as e:state.update(status='protocol_failure',error=repr(e));save(owner/'status.json',state);raise
 finally:(owner/'controller.lock').unlink(missing_ok=True)
if __name__=='__main__':main()
