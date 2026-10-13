#!/usr/bin/env python3
"""Durable sequential dataset/arm gates, no implicit full-run authorization."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

OWNER = Path(__file__).resolve().parents[1]
ROOT = OWNER.parents[2]


def save(path, payload):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run-id', required=True)
    p.add_argument('--dataset', choices=('hotpotqa', 'two_wiki', 'musique'), default='hotpotqa')
    p.add_argument('--max-stage', type=int, choices=(1, 10), default=10)
    a = p.parse_args()
    if not all(c.isalnum() or c in '-_' for c in a.run_id):
        raise ValueError('Unsafe output ID')
    queue = OWNER / 'logs' / (a.run_id + '-queue.json')
    state = {'started_at': datetime.now(timezone.utc).isoformat(), 'status': 'running', 'completed': [], 'pid': os.getpid()}
    save(queue, state)
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
    for arm in ('native-top5', 'native-top20', 'dcd-all', 'dcd-sef'):
        for n in (1, 10):
            if n > a.max_stage:
                continue
            target = OWNER / 'results' / a.run_id / arm / a.dataset / f'metrics-{n}.json'
            if target.exists():
                state['completed'].append(f'{arm}/{n}:reused')
                continue
            args = ['--dataset', a.dataset, '--arm', arm, '--limit', str(n), '--run-id', a.run_id]
            log = OWNER / 'logs' / f'{a.run_id}-{arm}-{n}.log'
            state['current'] = f'{arm}/{n}'
            save(queue, state)
            with log.open('a') as f:
                for script, extra in (('run_online_cost.py', ['--workers', '5']), ('score_online_cost.py', [])):
                    cmd = [sys.executable, '-u', str(OWNER / 'scripts' / script), *args, *extra]
                    result = subprocess.run(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
                    if result.returncode:
                        state.update(status='protocol_failure', failed_command=cmd, returncode=result.returncode)
                        save(queue, state)
                        return
            state['completed'].append(f'{arm}/{n}')
            save(queue, state)
    state.update(status='smoke10_complete_awaiting_audit', ended_at=datetime.now(timezone.utc).isoformat())
    save(queue, state)


if __name__ == '__main__':
    main()
