#!/usr/bin/env python3
"""Authorized diagnostic full budget-control queue, sequential arms, no retrieval."""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from run import OWNER, ROOT, atomic, owned_output, prepare


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source-root', type=Path, required=True)
    p.add_argument('--reuse-root', type=Path, required=True)
    p.add_argument('--config', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--workers', type=int, default=3)
    p.add_argument('--authorized-full', action='store_true')
    p.add_argument('--execute', action='store_true')
    a = p.parse_args()
    output = owned_output(a.output, [a.source_root, a.reuse_root])
    if a.workers < 1: raise ValueError('Invalid workers')
    print('24 arms x1000, up to240 smoke10 successes reused:23760 new local QA calls; no retrieval/SEF calls', flush=True)
    if not a.execute: return
    if not a.authorized_full: raise ValueError('Explicit full authorization required')
    output.mkdir(parents=True, exist_ok=True)
    cfg = output/'common.yaml'
    if cfg.exists() and cfg.read_bytes() != a.config.read_bytes(): raise ValueError('Changed generation config')
    if not cfg.exists(): cfg.write_bytes(a.config.read_bytes())
    state = {'status': 'running', 'workers': a.workers, 'completed': [], 'failed': [],
             'authorization': 'human_authorized_gate_skip', 'skipped_gate': 'smoke-100',
             'instruction': '将刚才补充实验串联，启动full --workers=3并后台运行',
             'scope': '3datasets x(native top5/top10/matched/sef/all + dcd matched/sef/all),1000canonical queries',
             'known_regression': 'HotpotQA smoke10 SEF F1 .6867 vs matched .7867; diagnostic full, not quality promotion',
             'source_commit': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
    env = dict(os.environ, PYTHONPATH=str(ROOT/'src'))
    atomic(output/'authorization.json', {**state, 'timestamp': datetime.datetime.now().astimezone().isoformat()})
    for ds in ('hotpotqa', 'two_wiki', 'musique'):
        for family, modes, source, sef in [('native', ('top5','top10','matched','sef','all'), 'native20','native20-sef'),
                                            ('dcd', ('matched','sef','all'), 'dcd-all','dcd-sef')]:
            sd = a.source_root/'full'/source/ds; sf = a.source_root/'full'/sef/ds
            # Wait for owning main queue to close both sources. Never reuse partial1000 snapshots.
            while not all((d/'closed.json').exists() and len(list((d/'results').glob('*.json'))) == 1000 for d in (sd, sf)):
                state.update(status='waiting_for_source', current=f'{family}/{ds}', waiting_paths=[str(sd),str(sf)])
                atomic(output/'queue.json', state); time.sleep(30)
            for mode in modes:
                run = output/'full'/f'{family}-{mode}'/ds;run.mkdir(parents=True, exist_ok=True)
                state.update(status='running', current=f'{family}-{mode}/{ds}');atomic(output/'queue.json', state)
                cmd = [str(OWNER/'run.py'),'--dataset',ds,'--family',family,'--mode',mode,'--source-dir',str(sd),
                       '--config',str(cfg),'--limit','1000','--workers',str(a.workers),'--output',str(run),
                       '--reuse-dir',str(a.reuse_root/'smoke-10'/f'{family}-{mode}'/ds),'--execute']
                if mode in ('matched','sef'):cmd += ['--sef-dir',str(sf)]
                rc = 1
                # Separate bounded recovery; existing successful item files never regenerated.
                for attempt in range(2):
                    with (run/'run.log').open('a') as log:
                        rc = subprocess.run([sys.executable,*cmd],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
                    if rc == 0: break
                if rc == 0:
                    with (run/'score.log').open('a') as log:
                        rc = subprocess.run([sys.executable,str(OWNER/'score.py'),'--dataset',ds,'--run-dir',str(run)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
                entry={'arm':state['current'],'output':str(run),'returncode':rc}
                state['failed' if rc else 'completed'].append(entry);atomic(output/'queue.json',state)
                with (OWNER/'metrics-register.md').open('a') as register:
                    register.write(f'\n| {datetime.datetime.now().astimezone().isoformat()} | {state["current"]} | full | see reconciliation | {run}/offline-metrics.json | {state["source_commit"]} | human_authorized_gate_skip; '+('failed, metric file may be absent' if rc else 'complete; QA replay')+' |\n')
        for family in ('native','dcd'):
            before=output/'full'/f'{family}-matched'/ds;after=output/'full'/f'{family}-sef'/ds;target=output/'reports'/f'{ds}-{family}-matched-vs-sef.json'
            if not target.exists() and all((d/'offline-metrics.json').exists() for d in (before,after)):
                with (output/'summary.log').open('a') as log:
                    rc=subprocess.run([sys.executable,str(OWNER/'summarize.py'),'--before',str(before),'--after',str(after),'--output',str(target)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
                if rc:state['failed'].append({'arm':f'{family}/{ds}/summary','returncode':rc})
    state['status']='complete' if not state['failed'] else 'partial_failure';atomic(output/'queue.json',state)


if __name__ == '__main__': main()
