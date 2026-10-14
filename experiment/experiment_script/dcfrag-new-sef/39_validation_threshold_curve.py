#!/usr/bin/env python3
"""Fixed-checkpoint validation curves only; no model/API calls or test labels."""
import argparse
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        raise FileExistsError('Keep previous analysis')
    report = {'scope': 'validation only; weak-negative deletion is not semantic-noise ground truth',
              'no_model_calls': True, 'models': []}
    for family, name, thresholds in [
        ('dense', 'modernbert-base-v4-recall-seed42-weight1-b16a8', [0,.003,.006,.009,.015,.03,.05,.1,.2,.3,.5]),
        ('random', 'modernbert-base-v4-random-negatives-recall-seed42-weight1-b16a8', [0,.1,.2,.3,.4,.5,.569,.65,.75,.85,.9])]:
        run = ROOT / 'SEF/outputs/modernbert_base_weight1' / family / name
        m = json.loads((run/'run_manifest.json').read_text())
        data = Path(m['config']['training']['dataset_root'])/'validation.jsonl'
        rows = [json.loads(l) for l in data.read_text().splitlines() if l.strip()]
        with np.load(run/'validation-probabilities-step-1742.npz') as d:
            probs, labels = d['probabilities'], d['labels']
        assert np.array_equal(labels, [r['label'] for r in rows])
        points=[]
        for tau in thresholds:
            keep=probs>=tau; pos=labels==1; neg=labels==0
            groups={ds:float(keep[np.array([r['dataset']==ds for r in rows]) & pos].mean()) for ds in ('hotpotqa','two_wiki','musique')}
            points.append({'threshold':tau,'positive_recall':float(keep[pos].mean()),
                'weak_negative_deletion':float((~keep[neg]).mean()),'pair_deletion':float((~keep).mean()),
                'positive_recall_per_dataset':groups})
        report['models'].append({'family':family,'checkpoint':str(run/'checkpoint-step-00001742'),
                               'validation_pairs':6000,'points':points})
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    for m in report['models']:
        print(m['family'])
        for r in m['points']:print(r['threshold'],round(r['positive_recall']*100,2),round(r['weak_negative_deletion']*100,2),round(r['pair_deletion']*100,2))


if __name__=='__main__':main()
