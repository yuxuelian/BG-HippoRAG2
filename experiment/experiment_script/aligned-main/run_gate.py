#!/usr/bin/env python3
"""Serial gate driver for the K-aligned main comparison (datasets serial, arms serial, 10 workers each).

For every dataset: BG-HippoRAG2 (dense-egr) first, because it defines K_q; then HippoRAG2 at K_q
(native-matched), PropRAG, SDRAG and S2G-RAG with K_q read from the BG root of the same stage.
A completed root is skipped; an existing incomplete root aborts (never overwritten).
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ALL = Path('/home/kaibo/all-paper/BG-HippoRAG2')
BG = ALL / 'BG-HippoRAG2-code'
PY = '/home/kaibo/miniconda3/envs/{}/bin/python'
ROOT = 'experiment/experiment_results/aligned-main-v1'
S2G_NAME = {'hotpotqa': 'hotpotqa', 'two_wiki': '2wiki', 'musique': 'musique'}
ARMS = ['dense-egr', 'native-matched', 'proprag', 'sdrag', 's2g']
ABLATION = ['native5', 'dense', 'egr']  # metered for the efficiency table; own K, no --k-from


def complete(root):
    m = root / 'run-manifest.json'
    return m.exists() and json.loads(m.read_text()).get('status') == 'complete'


def plan(ds, arm, stage):
    bg_root = BG / ROOT / ds / 'dense-egr' / stage
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    if arm in ('dense-egr', 'native-matched', *ABLATION):
        out = BG / ROOT / ds / arm / stage
        env.update(PYTHONPATH='src', LD_LIBRARY_PATH='/home/kaibo/miniconda3/envs/hippo-rag/lib:' + env.get('LD_LIBRARY_PATH', ''))
        cmd = [PY.format('hippo-rag'), 'experiment/experiment_script/aligned-main/run_hipporag_family.py', '--dataset', ds,
               '--arm', arm, '--stage', stage, '--output', str(out.relative_to(BG))]
        if arm == 'native-matched':
            cmd += ['--k-from', str(bg_root)]
        return BG, out, cmd, env
    if arm == 'proprag':
        base = ALL / 'baseline/PropRAG'
        out = base / ROOT / ds / stage
        cmd = [PY.format('prop-rag'), 'experiment/experiment_script/run_aligned.py', '--dataset', ds, '--stage', stage,
               '--output', str(out.relative_to(base)), '--k-from', str(bg_root)]
        return base, out, cmd, env
    if arm == 'sdrag':
        base = ALL / 'baseline/SDRAG'
        out = base / ROOT / ds / stage
        cmd = [PY.format('hippo-rag'), 'experiment/experiment_script/run_sdraq_aligned.py', '--dataset', ds, '--stage', stage,
               '--output', str(out.relative_to(base)), '--k-from', str(bg_root)]
        return base, out, cmd, env
    base = ALL / 'baseline/S2G-RAG'
    out = base / ROOT / S2G_NAME[ds] / stage
    cmd = [PY.format('hippo-rag'), 'experiment/experiment_script/run_aligned.py', '--dataset', S2G_NAME[ds], '--stage', stage,
           '--output', str(out.relative_to(base)), '--k-from', str(bg_root)]
    return base, out, cmd, env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', choices=['smoke-1', 'smoke-100', 'full'], required=True)
    ap.add_argument('--datasets', nargs='+', default=['hotpotqa', 'two_wiki', 'musique'])
    ap.add_argument('--arms', nargs='+', default=ARMS, choices=ARMS + ABLATION)
    a = ap.parse_args()
    for ds in a.datasets:
        for arm in a.arms:
            cwd, out, cmd, env = plan(ds, arm, a.stage)
            if a.stage == 'full':  # approved: copy the audited smoke-100 prefix (hash-verified by the runner), run the suffix
                prefix = out.parent / 'smoke-100'
                assert complete(prefix), f'audited prefix missing: {prefix}'
                cmd += ['--reuse-prefix', str(prefix)]
            if complete(out):
                print(f'[skip] {ds}/{arm}/{a.stage} complete', flush=True)
                continue
            assert not out.exists(), f'incomplete root exists, move it aside first: {out}'
            log = out.parent / f'{out.name}.log'
            log.parent.mkdir(parents=True, exist_ok=True)
            print(f'[run ] {ds}/{arm}/{a.stage}', flush=True)
            with log.open('w') as f:
                rc = subprocess.run(cmd, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
            print(f'[done] {ds}/{arm}/{a.stage} rc={rc}', flush=True)
            if rc != 0 or not complete(out):
                sys.exit(f'FAILED {ds}/{arm}/{a.stage}; see {log}')


if __name__ == '__main__':
    main()
