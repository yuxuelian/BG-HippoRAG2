#!/usr/bin/env python3
"""Descriptive high-tau frontier: stop per dataset/model at relative F1 drop >=2%."""
import json,os,subprocess,sys,time
from pathlib import Path
from datetime import datetime,timezone

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
GRID={'dense':[.06,.1,.2,.4,.6,.8,.9,.95,.98,.99,.995,.999,1.],
      'random':[.9,.95,.98,.99,.995,.999,1.]}


def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def load(p):return json.loads(p.read_text())
def crossed(base,current):return current<=.98*base


def main():
    owner=ROOT/'experiment/experiment_results/sef-threshold-boundary-01'
    if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Only owner local copy')
    source=ROOT/'experiment/experiment_results/sef-test-sensitivity-01'
    state={'status':'waiting_for_initial_sensitivity','pid':os.getpid(),'completed':[],
        'rule':'F1_tau <= 0.98 * F1_0, per dataset and model; descriptive only',
        'created_at':datetime.now(timezone.utc).isoformat()}
    def save():atomic(owner/'status.json',state)
    save()
    try:
        while True:
            s=load(source/'full-status.json')
            if s['status']=='all_full_complete_awaiting_audit':break
            if s['status']!='running':state.update(status='blocked_by_sensitivity_failure',upstream=s);save();return
            state['upstream_current']=s.get('current');save();time.sleep(30)
        env={**os.environ,'PYTHONPATH':str(ROOT/'src')}
        for ds in ('hotpotqa','two_wiki','musique'):
            for family in ('dense','random'):
                key=ds+'/'+family;state.update(status='running',current=key);save()
                src=source/ds/family;summary=load(src/'summary-1000.json');contract=load(src/'contract.json')
                base=next(c['f1'] for c in summary['conditions'] if c['tau']==0)
                if base<=0:raise ValueError('Zero F1 baseline has undefined relative loss')
                from importlib.machinery import SourceFileLoader
                worker=SourceFileLoader('boundary_worker',str(owner/'scripts/03_run_sef_followup_arm.py')).load_module()
                for cond in summary['conditions']:
                    rows=[load(p) for p in (src/f'tau-{cond["tau"]:.6f}'/'items').glob('*.json')]
                    if len(rows)!=1000 or len({r['query_id'] for r in rows})!=1000 or any(r['status']!='success' or r['fingerprint']!=worker.digest(contract) for r in rows):raise ValueError('Initial sensitivity invalid')
                curve=[{'tau':c['tau'],'f1':c['f1'],'relative_drop':1-c['f1']/base,'source':str(src/'summary-1000.json')} for c in summary['conditions']]
                existing=next((c for c in sorted(curve,key=lambda x:x['tau']) if c['tau']>0 and crossed(base,c['f1'])),None)
                result={'dataset':ds,'family':family,'baseline_f1':base,'relative_loss_limit':.02,'formal_threshold':contract['formal_threshold'],
                    'no_parameter_selection':True,'curve':curve,'status':'crossed_in_initial_grid' if existing else 'exploring'}
                done=existing is not None
                for tau in ([] if done else GRID[family]):
                    folder=owner/ds/f'{family}-tau-{tau:.6f}';target=folder/'summary-1000.json'
                    state['current_tau']=tau;save()
                    if not target.exists():
                        with (owner/'logs'/f'{ds}-{family}-{tau:.6f}.log').open('a') as log:
                            command=[sys.executable,'-u',str(owner/'scripts/03_run_sef_followup_arm.py'),'--run-id',owner.name,
                                '--dataset',ds,'--arm','native-boundary','--family',family,'--tau',str(tau),'--workers','5','--execute']
                            p=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
                        if p.returncode:raise RuntimeError('Boundary arm failed; inspect log, preserve successes')
                    s=load(target)
                    if s['n']!=1000 or s['protocol']['failed'] or s['protocol']['duplicates']:raise ValueError('Boundary accounting error')
                    rows=[load(p) for p in (folder/'items').glob('*.json')]
                    if len(rows)!=1000 or len({r['query_id'] for r in rows})!=1000 or any(r['status']!='success' for r in rows):raise ValueError('Boundary missing success files')
                    curve.append({'tau':tau,'f1':s['f1'],'relative_drop':1-s['f1']/base,'source':str(target)})
                    result['curve']=curve
                    if crossed(base,s['f1']):result['status']='relative_2pct_crossed';done=True
                    elif tau==1.:result['status']='threshold_domain_exhausted_without_2pct_drop';done=True
                    atomic(owner/ds/f'{family}-boundary.json',result)
                    if done:break
                ordered=sorted(curve,key=lambda x:x['tau']);hit=next((x for x in ordered if x['tau']>0 and crossed(base,x['f1'])),None)
                if hit:
                    lower=max((x['tau'] for x in ordered if x['tau']<hit['tau']),default=0.)
                    result['first_observed_crossing']=hit['tau'];result['grid_bracket']=[lower,hit['tau']]
                result['interpretation']='Observed grid frontier only; non-monotonic F1 possible; no formal threshold promotion.'
                atomic(owner/ds/f'{family}-boundary.json',result)
                state['completed'].append(key);save()
        state.update(status='all_boundary_groups_complete',finished_at=datetime.now(timezone.utc).isoformat());save()
    except Exception as exc:
        state.update(status='protocol_failure',error=repr(exc));save();raise


if __name__=='__main__':main()
