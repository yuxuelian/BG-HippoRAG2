#!/usr/bin/env python3
"""Sequential smoke1/10 acceptance queue; no automatic quality-gate bypass."""
import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path
from budget_control_runtime import ROOT, OWNER, SCRIPTS, atomic, owned_output


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source-root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--config', type=Path, required=True)
    p.add_argument('--workers', type=int, default=3)
    p.add_argument('--execute', action='store_true')
    a = p.parse_args()
    output = owned_output(a.output, [a.source_root])
    if a.workers < 1: raise ValueError('Invalid workers')
    print('24 arms x (smoke1 + smoke10) = 264 maximum QA calls; sequential arms, no smoke100/full')
    if not a.execute: return
    output.mkdir(parents=True, exist_ok=True)
    frozen = output/'common.yaml'
    if frozen.exists() and frozen.read_bytes() != a.config.read_bytes(): raise ValueError('Changed config')
    if not frozen.exists(): frozen.write_bytes(a.config.read_bytes())
    state = {'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
             'workers': a.workers, 'planned_new_calls_max': 264, 'stages': [1, 10], 'status': 'running', 'completed': [], 'failed': []}
    atomic(output/'queue.json', state)
    env = dict(os.environ, PYTHONPATH=str(ROOT/'src'))
    def call(command, log):
        with log.open('a') as handle:
            return subprocess.run([sys.executable, *command], cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT).returncode
    blocked = set()
    for n in (1, 10):
        for ds in ('hotpotqa', 'two_wiki', 'musique'):
            for family, modes, source, sef in [('native', ('top5', 'top10', 'matched', 'sef', 'all'), 'native20', 'native20-sef'),
                                                ('dcd', ('matched', 'sef', 'all'), 'dcd-all', 'dcd-sef')]:
                for mode in modes:
                    key = f'{family}-{mode}/{ds}'
                    if key in blocked: continue
                    run = output/f'smoke-{n}'/f'{family}-{mode}'/ds
                    run.mkdir(parents=True, exist_ok=True)
                    cmd = [str(SCRIPTS/'21_run_budget_control.py'), '--dataset', ds, '--family', family, '--mode', mode,
                           '--source-dir', str(a.source_root/'smoke-100'/source/ds), '--config', str(frozen),
                           '--limit', str(n), '--workers', str(a.workers), '--output', str(run), '--execute']
                    if mode in ('matched', 'sef'): cmd += ['--sef-dir', str(a.source_root/'smoke-100'/sef/ds)]
                    rc = call(cmd, run/'run.log')
                    if rc == 0: rc = call([str(SCRIPTS/'22_score_budget_control.py'), '--dataset', ds, '--run-dir', str(run)], run/'score.log')
                    if rc:
                        blocked.add(key); state['failed'].append({'stage': n, 'arm': key, 'log': str(run)})
                    else:
                        state['completed'].append({'stage': n, 'arm': key, 'metrics': str(run/'offline-metrics.json')})
                        register = OWNER/'metrics-register.md'
                        entry = f'| {datetime.datetime.now().astimezone().isoformat()} | {key} | smoke-{n} | {n}/{n} | {run}/offline-metrics.json | {state["source_commit"]} | complete; QA replay; quality review pending |\n'
                        existing = register.read_text() if register.exists() else '# Budget-control metric register\n\n| Time | Arm | Stage | Items | Metrics | Source | Status |\n|---|---|---|---|---|---|---|\n'
                        if str(run/'offline-metrics.json') not in existing: register.write_text(existing+entry)
                    atomic(output/'queue.json', state)
    for ds in ('hotpotqa', 'two_wiki', 'musique'):
        for family in ('native', 'dcd'):
            base = output/'smoke-10'/f'{family}-matched'/ds
            after = output/'smoke-10'/f'{family}-sef'/ds
            target = output/'reports'/f'{ds}-{family}-matched-vs-sef.json'
            if not target.exists() and all((p/'offline-metrics.json').exists() for p in (base, after)):
                rc = call([str(SCRIPTS/'23_summarize_budget_controls.py'), '--before', str(base), '--after', str(after), '--output', str(target)], output/'summary.log')
                if rc: state['failed'].append({'stage': 'summary', 'arm': f'{family}/{ds}', 'log': str(output/'summary.log')})
    state['status'] = 'needs_quality_review' if not state['failed'] else 'partial_failure'
    atomic(output/'queue.json', state)


if __name__ == '__main__': main()
