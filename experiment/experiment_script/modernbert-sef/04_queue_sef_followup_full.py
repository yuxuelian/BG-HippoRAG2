#!/usr/bin/env python3
"""Wait for 24000 sensitivity conditions, audit, then run 15000 followups."""
from datetime import datetime,timezone
import json,os
from pathlib import Path
import subprocess,sys,time
import requests,yaml

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())


def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)


def main():
    owner=ROOT/'experiment/experiment_results/sef-followup-full-01'
    if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Only owning copy executable')
    source=ROOT/'experiment/experiment_results/sef-test-sensitivity-01'
    state={'status':'waiting_for_sensitivity','pid':os.getpid(),'completed':[],'created_at':datetime.now(timezone.utc).isoformat(),
        'authorization':'用户要求将15000QA加入队列，当前24000完成后自动执行；全部直接full，跳过1/10/100'}
    def save():atomic(owner/'status.json',state)
    save()
    while True:
        s=json.loads((source/'full-status.json').read_text())
        if s['status']=='all_full_complete_awaiting_audit':break
        if s['status']!='running':state.update(status='blocked_by_sensitivity_failure',sensitivity_state=s);save();return
        state['sensitivity_current']=s.get('current');state['last_checked']=datetime.now(timezone.utc).isoformat();save();time.sleep(30)
    # Every required item and request must close before the dependent queue starts.
    for ds in ('hotpotqa','two_wiki','musique'):
        for family in ('dense','random'):
            folder=source/ds/family;summary=json.loads((folder/'summary-1000.json').read_text())
            if len(summary['conditions'])!=4:raise ValueError('Sensitivity grid incomplete')
            for cond in summary['conditions']:
                p=folder/f'tau-{cond["tau"]:.6f}'
                files=list((p/'items').glob('*.json'))
                if cond['n']!=1000 or len(files)!=1000:raise ValueError('Sensitivity accounting incomplete')
                rows=[json.loads(f.read_text()) for f in files]
                if len({r['query_id'] for r in rows})!=1000 or any(r['status']!='success' for r in rows):raise ValueError('Invalid sensitivity outputs')
                for req in list((p/'requests').glob('*.json'))+list((p/'recovery-requests').glob('*.json')):
                    r=json.loads(req.read_text())
                    if r['status']!='responded' or r['http_status']!=200:raise ValueError('Unresolved sensitivity request')
    state.update(status='waiting_for_boundary_extension',sensitivity_audit='passed_24_conditions_full_count_request_closure');save()
    boundary=ROOT/'experiment/experiment_results/sef-threshold-boundary-01/status.json'
    while True:
        if not boundary.exists():time.sleep(30);continue
        b=json.loads(boundary.read_text())
        if b['status']=='all_boundary_groups_complete':break
        if b['status'] in ('protocol_failure','blocked_by_sensitivity_failure'):
            state.update(status='blocked_by_boundary_failure',boundary_state=b);save();return
        state['boundary_current']=b.get('current');save();time.sleep(30)
    state.update(status='running');save()
    models=yaml.safe_load((owner/'configs/selected_sef_models.yaml').read_text())['models']
    env={**os.environ,'PYTHONPATH':str(ROOT/'src')}
    # Candidate-only controls depend on Dense count, so filter arms run first.
    for ds in ('hotpotqa','two_wiki','musique'):
        for arm in ('dcd-dense-sef','dcd-random-sef','native-at-xN','native-at-xD','dcd-prefix-at-xD'):
            key=ds+'/'+arm;state['current']=key;save()
            target=owner/ds/arm/'summary-1000.json'
            if target.exists():
                d=json.loads(target.read_text())
                if d.get('n')!=1000 or d.get('status')!='completed':raise ValueError('Invalid prior summary')
                state['completed'].append(key+':reused');save();continue
            proc=None;service_log=None
            try:
                if arm.endswith('-sef'):
                    family='random' if arm=='dcd-random-sef' else 'dense'
                    try:
                        r=requests.get('http://127.0.0.1:12006/status',timeout=3)
                        if r.status_code==200:raise RuntimeError('Temporary service port already owned')
                    except requests.ConnectionError:pass
                    service_log=(owner/'logs'/f'{ds}-{arm}-service.log').open('a')
                    proc=subprocess.Popen(['/home/kaibo/miniconda3/envs/flagembedding/bin/python','-u',str(owner/'scripts/09_modernbert_inference_service.py'),
                        '--checkpoint',models[family]['checkpoint'],'--device','cuda:1','--port','12006','--batch-size','4','--max-length','2048'],
                        cwd=ROOT,stdout=service_log,stderr=subprocess.STDOUT,start_new_session=True)
                    state['owned_service_pid']=proc.pid;save()
                    for _ in range(30):
                        if proc.poll() is not None:raise RuntimeError('Owned service exited')
                        time.sleep(1)
                        try:
                            r=requests.get('http://127.0.0.1:12006/status',timeout=3);r.raise_for_status()
                            if r.json()['checkpoint']!=models[family]['checkpoint']:raise ValueError('Model identity mismatch')
                            break
                        except requests.ConnectionError:continue
                    else:raise RuntimeError('Service health timeout')
                with (owner/'logs'/f'{ds}-{arm}.log').open('a') as log:
                    command=[sys.executable,'-u',str(owner/'scripts/03_run_sef_followup_arm.py'),'--dataset',ds,'--arm',arm,'--workers','5','--execute']
                    result=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
                if result.returncode:raise RuntimeError('Arm failed; inspect log; success outputs preserved')
                summary=json.loads(target.read_text())
                if summary['n']!=1000 or summary['protocol']['failed'] or summary['protocol']['duplicates']:raise ValueError('Arm summary invalid')
                state['completed'].append(key);save()
            except Exception as exc:
                state.update(status='protocol_failure',error=repr(exc));save();return
            finally:
                if proc and proc.poll() is None:
                    try:
                        r=requests.get('http://127.0.0.1:12006/status',timeout=3);atomic(owner/'logs'/f'{ds}-{arm}-service-final.json',r.json())
                        requests.post('http://127.0.0.1:12006/shutdown',json={},timeout=10)
                    except requests.RequestException:pass
                    try:proc.wait(timeout=15)
                    except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=15)
                if service_log:service_log.close()
    state.update(status='all_15_followup_arms_complete_pending_offline_audit',finished_at=datetime.now(timezone.utc).isoformat());save()


if __name__=='__main__':main()
