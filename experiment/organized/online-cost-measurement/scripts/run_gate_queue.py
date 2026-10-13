#!/usr/bin/env python3
"""Durable sequential dataset/arm gates, no implicit full-run authorization."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import requests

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
    p.add_argument('--max-stage', type=int, choices=(1, 10, 100, 1000), default=10)
    p.add_argument('--reuse-prefix-run', help='Audited 10-question run; avoids rerunning successful gate items')
    a = p.parse_args()
    if not all(c.isalnum() or c in '-_' for c in a.run_id):
        raise ValueError('Unsafe output ID')
    queue = OWNER / 'logs' / (a.run_id + '-queue.json')
    state = {'started_at': datetime.now(timezone.utc).isoformat(), 'status': 'running', 'completed': [], 'pid': os.getpid()}
    save(queue, state)
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
    for arm in ('native-top5', 'native-top20', 'dcd-all', 'dcd-sef'):
        for n in (1, 10, 100, 1000):
            if n > a.max_stage:
                continue
            target = OWNER / 'results' / a.run_id / arm / a.dataset / f'metrics-{n}.json'
            if target.exists():
                state['completed'].append(f'{arm}/{n}:reused')
                continue
            prefix = OWNER / 'results' / a.reuse_prefix_run / arm / a.dataset if a.reuse_prefix_run else None
            if prefix and n in (1, 10, 100):
                if not (prefix / f'metrics-{n}.json').exists():
                    raise ValueError('Missing audited prefix gate')
                state['completed'].append(f'{arm}/{n}:reference:{prefix}')
                continue
            args = ['--dataset', a.dataset, '--arm', arm, '--limit', str(n), '--run-id', a.run_id]
            log = OWNER / 'logs' / f'{a.run_id}-{arm}-{n}.log'
            state['current'] = f'{arm}/{n}'
            save(queue, state)
            # The lazy SEF service may exit after 120s idle; start only before its arm.
            if arm == 'dcd-sef':
                protocol = json.loads((OWNER / 'configs/protocol.json').read_text())
                endpoint = protocol['sef']['endpoint']
                try:
                    health = requests.get(endpoint + '/status', timeout=5)
                    health.raise_for_status()
                    if health.json()['checkpoint'] != protocol['sef']['checkpoint']:
                        raise ValueError('Existing SEF checkpoint differs; do not replace it')
                except requests.ConnectionError:
                    service_log = (OWNER / 'logs' / (a.run_id + '-sef-service.log')).open('a')
                    proc = subprocess.Popen(['/home/kaibo/miniconda3/envs/flagembedding/bin/python', '-u',
                        str(OWNER / 'scripts/sef_inference_service.py'), '--checkpoint', protocol['sef']['checkpoint'],
                        '--device', 'cuda:1', '--port', '12003'], stdout=service_log, stderr=subprocess.STDOUT,
                        cwd=ROOT, start_new_session=True)
                    state['owned_sef_pid'] = proc.pid
                    save(queue, state)
                    for _ in range(20):
                        time.sleep(1)
                        try:
                            health = requests.get(endpoint + '/status', timeout=2)
                            health.raise_for_status()
                            break
                        except requests.RequestException:
                            if proc.poll() is not None:
                                raise RuntimeError('Owned SEF service exited before health check')
                    else:
                        raise RuntimeError('SEF service did not become healthy')
            with log.open('a') as f:
                for script, extra in (('run_online_cost.py', ['--workers', '5'] + (['--reuse-prefix-dir', str(prefix)] if prefix else [])), ('score_online_cost.py', [])):
                    cmd = [sys.executable, '-u', str(OWNER / 'scripts' / script), *args, *extra]
                    result = subprocess.run(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
                    if result.returncode:
                        state.update(status='protocol_failure', failed_command=cmd, returncode=result.returncode)
                        save(queue, state)
                        return
            state['completed'].append(f'{arm}/{n}')
            save(queue, state)
    state.update(status='full_complete_awaiting_audit' if a.max_stage == 1000 else f'smoke{a.max_stage}_complete_awaiting_audit', ended_at=datetime.now(timezone.utc).isoformat())
    save(queue, state)


if __name__ == '__main__':
    main()
