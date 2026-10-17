#!/usr/bin/env python3
"""User-authorized direct full frozen-input QA reconciliation queue."""
import json,os,sys,time,subprocess
from pathlib import Path
from datetime import datetime,timezone
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def load(p):return json.loads(p.read_text())
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 owner=ROOT/'experiment/experiment_results/unified-qa-full-01'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Owner copy only')
 # Exclusive controller prevents duplicate batches. Stale locks require explicit audit.
 lock=owner/'controller.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
 state={'status':'running','pid':os.getpid(),'completed':[],'started_at':datetime.now(timezone.utc).isoformat(),'authorization':'direct full; unified QA protocol, no legacy answers'}
 def save():atomic(owner/'status.json',state)
 env={**os.environ,'PYTHONPATH':str(ROOT/'src')};save()
 def run(ds,arm,extra=None):
  extra=extra or [];key=ds+'/'+arm+(' '+' '.join(extra) if extra else '');state['current']=key;save()
  folder=owner/ds/(arm if not extra else (extra[1] if arm=='dcd-variant' else f'{extra[1]}-tau-{float(extra[3]):.6f}'))
  summary=folder/'summary-1000.json'
  if summary.exists():
   s=load(summary)
   if s.get('status')!='completed' or s.get('n')!=1000:raise ValueError('Invalid completed summary')
   state['completed'].append(key);save();return
  command=[sys.executable,'-u',str(owner/'scripts/06_run_unified_full_arm.py'),'--dataset',ds,'--arm',arm,'--workers','5','--execute',*extra]
  with (owner/'logs'/('arm-'+str(len(state['completed']))+'.log')).open('a') as f:
   p=subprocess.run(command,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
  if p.returncode:raise RuntimeError('Arm protocol failure; inspect log, successful items preserved')
  state['completed'].append(key);save()
 try:
  for ds in ('hotpotqa','two_wiki','musique'):
   for arm in ('native-top5','native-top10','dcd-all','native-top20'):run(ds,arm)
  variants=('native10-raw10-dense10','native10-raw20-dense10','native10-raw30-dense10','native10-raw50-dense10','native5-raw30-dense15','native15-raw30-dense5')
  if (owner/'skip-dcd-variants.json').exists():
   state['cancelled_dcd_variants']=list(variants);save()
  else:
   for variant in variants:run('two_wiki','dcd-variant',['--variant',variant])
  # Lowest new count-loss that remains below the declared relative-2% boundary,
  # descending thresholds maximize observed filtering without best-answer selection.
  low={}
  for family,grid in [('dense',[.001,.0003,.0001]),('random',[.1,.03,.01])]:
   s=load(ROOT/'experiment/experiment_results/sef-test-sensitivity-01/musique'/family/'summary-1000.json');base=next(c['f1'] for c in s['conditions'] if c['tau']==0)
   low[family]={'baseline_f1':base,'tested':[],'compromise':None,'rule':'maximum observed context deletion among tested positive tau with relative F1 loss <2%'}
   for tau in grid:
    dest=owner/'musique'/f'{family}-tau-{tau:.6f}'
    run('musique','native-boundary',['--family',family,'--tau',str(tau)])
    r=load(dest/'summary-1000.json');drop=1-r['f1']/base;low[family]['tested'].append({'tau':tau,'relative_drop':drop,'summary':str(dest/'summary-1000.json')})
    if drop<.02:low[family]['compromise']=tau;break
   if low[family]['compromise'] is None:low[family]['status']='no_nonzero_compromise_observed_in_declared_grid'
   else:low[family]['status']='observed_compromise_found'
   atomic(owner/'musique-low-thresholds.json',low)
  state['status']='qa_complete_offline_analysis_running';save()
  with (owner/'logs/offline-analysis.log').open('a') as log:
   p=subprocess.run([sys.executable,str(owner/'scripts/08_collect_unified_metrics.py')],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  if p.returncode:raise RuntimeError('Offline analysis failed; QA outputs preserved')
  state.update(status='all_complete_awaiting_manuscript_table_audit',finished_at=datetime.now(timezone.utc).isoformat());save()
 except Exception as e:state.update(status='protocol_failure',error=repr(e));save();raise
 finally:lock.unlink(missing_ok=True)
if __name__=='__main__':main()
