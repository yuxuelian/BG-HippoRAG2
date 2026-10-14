#!/usr/bin/env python3
"""Independent bounded failure-retry supervisor; no index while main queue runs.

Waits for the specified owning queue process to exit, then retries only failure
records not superseded by valid success files. Never processes unattempted IDs.
"""
import argparse
import json
import os
import subprocess
import time
from pathlib import Path
import requests
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PYTHON = '/home/kaibo/miniconda3/envs/dcf-rag/bin/python'
SEF_PYTHON = '/home/kaibo/miniconda3/envs/flagembedding/bin/python'


def waiting_queue(pid):
    try:
        cmd = Path(f'/proc/{pid}/cmdline').read_bytes()
        return b'run_2x2_acceptance.py' in cmd
    except OSError:
        return False


def failed_ids(out):
    ids = []
    for failure in sorted((out / 'failed').glob('*.json')):
        try:
            row = json.loads((out / 'results' / failure.name).read_text())
            if row.get('status') == 'completed' and row.get('query_id') == failure.stem:
                continue
        except (OSError, ValueError):
            pass
        ids.append(failure.stem)
    return ids


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output-root', type=Path, required=True)
    p.add_argument('--wait-queue-pid', type=int, required=True)
    p.add_argument('--workers', type=int, default=8)
    a = p.parse_args()
    root = a.output_root.resolve()
    logroot = root / 'error-retry-pass'
    logroot.mkdir(exist_ok=True)
    while waiting_queue(a.wait_queue_pid):
        (logroot / 'status.json').write_text(json.dumps({'status': 'waiting_for_main_queue', 'main_pid': a.wait_queue_pid, 'updated_at': time.time()}))
        time.sleep(30)
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    outcomes = []
    for ds in ('hotpotqa', 'two_wiki', 'musique'):
        for arm in ('native20', 'native20-sef', 'dcd-all', 'dcd-sef'):
            out = root / 'full' / arm / ds
            pending = failed_ids(out)
            if not pending:
                continue
            print(f'RETRY {ds}/{arm}: {len(pending)} failure records', flush=True)
            if arm.endswith('sef'):
                spec = yaml.safe_load((root / 'configs' / f'{arm}.yaml').read_text())['modules']['sef']
                endpoint = spec['endpoint'].rstrip('/')
                try:
                    status = requests.get(endpoint + '/status', timeout=3).json()
                    if status.get('checkpoint') != spec['checkpoint']:
                        raise ValueError('SEF checkpoint mismatch')
                except requests.RequestException:
                    service_log = (logroot / 'service.log').open('a')
                    subprocess.Popen([SEF_PYTHON, str(ROOT / 'SEF/ft_script/bert_base/08_inference_service.py'), '--checkpoint', spec['checkpoint'], '--device', 'cuda:0'], cwd=ROOT, env=dict(os.environ, CUDA_VISIBLE_DEVICES='1'), stdout=service_log, stderr=subprocess.STDOUT, start_new_session=True)
                    for _ in range(60):
                        time.sleep(1)
                        try:
                            if requests.get(endpoint + '/status', timeout=3).json().get('checkpoint') == spec['checkpoint']:
                                break
                        except requests.RequestException:
                            pass
                    else:
                        outcomes.append({'dataset': ds, 'arm': arm, 'error': 'SEF readiness failed', 'remaining_ids': pending})
                        continue
            cmd = [PYTHON, str(HERE / 'run_end_to_end_full.py'), '--dataset', ds, '--output-dir', str(out), '--workers', str(a.workers), '--limit', '1000', '--execution-mode', 'failed', '--max-query-retries', '2', '--config', str(root / 'configs/common.yaml'), '--module-config', str(root / 'configs' / f'{arm}.yaml')]
            if arm.endswith('sef'):
                source = 'dcd-all' if arm == 'dcd-sef' else 'native20'
                cmd += ['--candidate-snapshot-dir', str(root / 'full' / source / ds)]
            with (logroot / f'{ds}-{arm}.log').open('a') as log:
                result = subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
                remaining = failed_ids(out)
                if not remaining:
                    subprocess.run([PYTHON, str(HERE / 'score_end_to_end_full.py'), '--dataset', ds, '--run-dir', str(out)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            outcomes.append({'dataset': ds, 'arm': arm, 'attempted_ids': pending, 'remaining_ids': remaining, 'returncode': result.returncode})
    (logroot / 'results.json').write_text(json.dumps(outcomes, indent=2))
    (logroot / 'status.json').write_text(json.dumps({'status': 'retry_pass_finished', 'remaining_failed_items': sum(len(x.get('remaining_ids', [])) for x in outcomes), 'updated_at': time.time()}))
    print('Failure retry pass finished', flush=True)


if __name__ == '__main__':
    main()
