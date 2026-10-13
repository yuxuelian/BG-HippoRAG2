#!/usr/bin/env python3
"""Authorized formal queue: sequential dataset processes, protocol fail-closed."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

OWNER = Path(__file__).resolve().parents[1]
ROOT = OWNER.parents[2]


def save(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def main():
    approval = json.loads((OWNER / 'FULL_AUTHORIZATION.json').read_text())
    if approval['instruction'] != '继续 完成full 实验':
        raise ValueError('Missing formal full authorization')
    state_path = OWNER / 'logs/formal-full-01-status.json'
    state = {'status': 'running', 'pid': os.getpid(), 'started_at': datetime.now(timezone.utc).isoformat(),
             'completed_datasets': [], 'authorization': str(OWNER / 'FULL_AUTHORIZATION.json')}
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
    save(state_path, state)
    for dataset in approval['scope']['datasets_sequential']:
        state['dataset'] = dataset
        save(state_path, state)
        run = 'formal-full-01-' + dataset
        command = [sys.executable, '-u', str(OWNER / 'scripts/run_gate_queue.py'), '--run-id', run,
                   '--dataset', dataset, '--max-stage', '1000']
        if dataset == 'hotpotqa':
            command += ['--reuse-prefix-run', 'bracket-repair-01']
        log = OWNER / 'logs' / (run + '-controller.log')
        with log.open('a') as f:
            process = subprocess.run(command, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
        queue = json.loads((OWNER / 'logs' / (run + '-queue.json')).read_text())
        if process.returncode or queue['status'] != 'full_complete_awaiting_audit':
            state.update(status='protocol_failure', queue=queue, returncode=process.returncode)
            save(state_path, state)
            return
        for arm in approval['scope']['arms_sequential']:
            directory = OWNER / 'results' / run / arm / dataset
            metrics = json.loads((directory / 'metrics-1000.json').read_text())
            if metrics['n'] != 1000 or metrics['protocol']['completed'] != 1000 or metrics['protocol']['failed'] or metrics['protocol']['duplicates']:
                raise ValueError('Full accounting invalid')
        state['completed_datasets'].append(dataset)
        save(state_path, state)
    state.update(status='all_full_complete_awaiting_audit', ended_at=datetime.now(timezone.utc).isoformat())
    save(state_path, state)


if __name__ == '__main__':
    main()
