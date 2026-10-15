#!/usr/bin/env python3
"""MuSiQue Random unprotected descriptive low-tau full extension, 8 workers."""
import json,os,sys,subprocess
from pathlib import Path
from datetime import datetime,timezone
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def load(p):return json.loads(p.read_text())
def save(p,d):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 owner=ROOT/'experiment/experiment_results/sef-random-low-threshold-full-01'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Owner copy only')
 fd=os.open(owner/'controller.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(fd)
 state={'status':'running','pid':os.getpid(),'completed':[],'started_at':datetime.now(timezone.utc).isoformat()};save(owner/'status.json',state)
 base=next(c['f1'] for c in load(ROOT/'experiment/experiment_results/sef-test-sensitivity-01/musique/random/summary-1000.json')['conditions'] if c['tau']==0)
 curve=[]
 try:
  for tau in (.003,.001,.0003,.0001,.00003,.00001):
   state['current_tau']=tau;save(owner/'status.json',state)
   folder=owner/'musique'/f'random-tau-{tau:.6f}';target=folder/'summary-1000.json'
   if not target.exists():
    with (owner/'logs'/f'tau-{tau:.6f}.log').open('a') as log:
     p=subprocess.run([sys.executable,'-u',str(owner/'scripts/19_run_low_threshold_arm.py'),'--run-id',owner.name,'--dataset','musique','--arm','native-boundary','--family','random','--tau',str(tau),'--workers','8','--execute'],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=log,stderr=subprocess.STDOUT)
    if p.returncode:raise RuntimeError('Arm failed; inspect log')
   s=load(target);rows=[load(p) for p in (folder/'items').glob('*.json')]
   if s['n']!=1000 or len(rows)!=1000 or len({r['query_id'] for r in rows})!=1000 or any(r['status']!='success' for r in rows):raise ValueError('Full accounting mismatch')
   drop=1-s['f1']/base;curve.append({'tau':tau,'f1':s['f1'],'relative_drop':drop,'summary':str(target)})
   state['completed'].append(tau);save(owner/'curve.json',{'baseline_f1':base,'curve':curve});save(owner/'status.json',state)
   if drop<.02:
    state.update(status='compromise_found_full_complete',compromise_tau=tau,relative_drop=drop,finished_at=datetime.now(timezone.utc).isoformat());save(owner/'status.json',state);return
  state.update(status='grid_exhausted_no_nonzero_compromise',finished_at=datetime.now(timezone.utc).isoformat());save(owner/'status.json',state)
 except Exception as e:state.update(status='protocol_failure',error=repr(e));save(owner/'status.json',state);raise
 finally:(owner/'controller.lock').unlink(missing_ok=True)
if __name__=='__main__':main()
