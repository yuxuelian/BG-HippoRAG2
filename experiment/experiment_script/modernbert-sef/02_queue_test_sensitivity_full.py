#!/usr/bin/env python3
"""Explicit direct-full descriptive sensitivity; local owned copies only."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import requests
import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())


def atomic(p, data):
    p.parent.mkdir(parents=True, exist_ok=True); temp=p.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n'); temp.replace(p)


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--run-id', default='sef-test-sensitivity-01'); a=parser.parse_args()
    if not all(c.isalnum() or c in '-_' for c in a.run_id): raise ValueError('Unsafe run ID')
    owner=ROOT/'experiment/experiment_results'/a.run_id
    if Path(__file__).resolve().parent != owner/'scripts': raise ValueError('Execute owned local copy only')
    models=yaml.safe_load((owner/'configs/selected_sef_models.yaml').read_text())['models']
    atomic(owner/'full-authorization.json', {'instruction':'请直接进行full实验',
        'human_authorized_gate_skip':True, 'skipped_gates':['smoke-100','other datasets smoke-1/10'],
        'datasets':['hotpotqa','two_wiki','musique'],'families':['dense','random'],'n_each':1000,
        'known_quality_regression':'Hotpot Dense .009 and Random .569/.85 smoke10 regressed; accepted for descriptive analysis',
        'threshold_selection':False,'formal_thresholds':{'dense':.009,'random':.2}})
    state={'status':'running','pid':os.getpid(),'completed':[], 'started_at':datetime.now(timezone.utc).isoformat()}
    atomic(owner/'full-status.json',state)
    env={**os.environ,'PYTHONPATH':str(ROOT/'src')}
    for ds in ('hotpotqa','two_wiki','musique'):
        for family in ('dense','random'):
            key=ds+'/'+family
            target=owner/ds/family/'summary-1000.json'
            if target.exists():
                state['completed'].append(key+':reused');continue
            state['current']=key;atomic(owner/'full-status.json',state)
            # Do not touch an unrelated service already bound to the temporary port.
            try:
                check=requests.get('http://127.0.0.1:12005/status',timeout=3)
                if check.status_code==200:raise RuntimeError('Port12005 already owned; stop rather than replace service')
            except requests.ConnectionError:pass
            with (owner/'logs'/f'{ds}-{family}-full-service.log').open('a') as service_log:
                proc=subprocess.Popen(['/home/kaibo/miniconda3/envs/flagembedding/bin/python','-u',
                    str(owner/'scripts/09_modernbert_inference_service.py'),'--checkpoint',models[family]['checkpoint'],
                    '--device','cuda:1','--port','12005','--batch-size','4','--max-length','2048'],
                    cwd=ROOT,stdout=service_log,stderr=subprocess.STDOUT,start_new_session=True)
                state['service_pid']=proc.pid;atomic(owner/'full-status.json',state)
                try:
                    for _ in range(30):
                        if proc.poll() is not None:raise RuntimeError('Owned service exited')
                        time.sleep(1)
                        try:
                            response=requests.get('http://127.0.0.1:12005/status',timeout=3);response.raise_for_status()
                            body=response.json()
                            if body['checkpoint']!=models[family]['checkpoint'] or body['max_length']!=2048:raise ValueError('Service protocol mismatch')
                            break
                        except requests.ConnectionError:continue
                    else:raise RuntimeError('Service health timeout')
                    with (owner/'logs'/f'{ds}-{family}-full.log').open('a') as log:
                        command=[sys.executable,'-u',str(owner/'scripts/01_test_threshold_sensitivity.py'),
                            '--dataset',ds,'--model-family',family,'--limit','1000','--workers','5',
                            '--run-id',a.run_id,'--resume-format-repair','--execute']
                        result=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
                    if result.returncode:raise RuntimeError('Full arm failed; inspect log')
                    summary=json.loads(target.read_text())
                    if len(summary['conditions'])!=4 or any(c['n']!=1000 or c['protocol']['failed'] for c in summary['conditions']):raise ValueError('Incomplete full metrics')
                except Exception as exc:
                    state.update(status='protocol_failure',error=repr(exc));atomic(owner/'full-status.json',state);return
                finally:
                    if proc.poll() is None:
                        try:
                            response=requests.get('http://127.0.0.1:12005/status',timeout=3)
                            atomic(owner/'logs'/f'{ds}-{family}-service-final.json',response.json())
                            requests.post('http://127.0.0.1:12005/shutdown',json={},timeout=10)
                        except requests.RequestException:pass
                        try:proc.wait(timeout=15)
                        except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=15)
            state['completed'].append(key);atomic(owner/'full-status.json',state)
    rows=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        for family in ('dense','random'):
            path=owner/ds/family/'summary-1000.json';summary=json.loads(path.read_text())
            rows.append({'dataset':ds,'family':family,'summary':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'conditions':summary['conditions']})
    atomic(owner/'full-summary.json',{'status':'all_full_complete','rows':rows,'formal_thresholds_unchanged':True,'test_threshold_selection':False})
    state.update(status='all_full_complete_awaiting_audit',finished_at=datetime.now(timezone.utc).isoformat())
    atomic(owner/'full-status.json',state)


if __name__=='__main__':main()
