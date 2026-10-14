#!/usr/bin/env python3
"""Offline-only score wrapper; never writes into upstream snapshot directories."""
import argparse
import subprocess
import sys
from pathlib import Path
from budget_control_runtime import OWNER, ROOT, owned_output


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', choices=('hotpotqa', 'two_wiki', 'musique'), required=True)
    p.add_argument('--run-dir', type=Path, required=True)
    a = p.parse_args()
    directory = owned_output(a.run_dir, [])
    if not (directory/'closed.json').exists(): raise ValueError('Only reconciled complete controls may be scored')
    import json
    sys.path.insert(0, str(ROOT/'experiment/experiment_script/dcfrag-new-sef'))
    from offline_analysis_common import read_results
    rows, contract = read_results(directory)
    if contract['dataset'] != a.dataset: raise ValueError('Scorer dataset mismatch')
    if any(r.get('fingerprint') != contract['fingerprint'] for r in rows): raise ValueError('Mixed item contracts')
    import os
    env = dict(os.environ, PYTHONPATH=str(ROOT/'src'))
    subprocess.run([sys.executable, str(ROOT/'experiment/experiment_script/dcfrag-new-sef/score_end_to_end_full.py'),
                    '--dataset', a.dataset, '--run-dir', str(directory)], env=env, cwd=ROOT, check=True)


if __name__ == '__main__': main()
