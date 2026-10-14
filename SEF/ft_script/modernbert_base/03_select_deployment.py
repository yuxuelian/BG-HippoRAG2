#!/usr/bin/env python3
"""Verify all saved validation probabilities and select deployment, no model load."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run-dir', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    root = a.run_dir.resolve()
    if a.output.exists():
        raise FileExistsError('Do not overwrite an existing selection')
    complete = json.loads((root / 'completed.json').read_text())
    selection = json.loads((root / 'checkpoint-selection.json').read_text())
    manifest = json.loads((root / 'run_manifest.json').read_text())
    if complete['status'] != 'complete' or complete['global_update_step'] != manifest['total_updates']:
        raise ValueError('Training not completed')
    data = Path(manifest['config']['training']['dataset_root']) / 'validation.jsonl'
    if sha(data) != manifest['immutable']['validation_jsonl_sha256']:
        raise ValueError('Validation data changed')
    rows = [json.loads(l) for l in data.read_text().splitlines() if l.strip()]
    labels = np.array([r['label'] for r in rows])
    groups = {ds: np.array([r['dataset'] == ds for r in rows]) for ds in ('hotpotqa', 'two_wiki', 'musique')}
    groups.update({f'musique_{h}hop': np.array([r['dataset'] == 'musique' and r.get('hop') == h for r in rows]) for h in (2, 3, 4)})
    pos, neg = labels == 1, labels == 0
    policy = selection['policy']
    reports = []
    for r in selection['all_checkpoints']:
        checkpoint = root / Path(r['checkpoint']).name
        with np.load(root / f'validation-probabilities-step-{r["step"]}.npz') as stored:
            probs = stored['probabilities']
            if not np.array_equal(labels, stored['labels']):
                raise ValueError('Probability label order differs')
        if len(probs) != 6000 or not np.isfinite(probs).all() or ((probs < 0) | (probs > 1)).any():
            raise ValueError('Invalid probabilities')
        candidates = []
        for tau in np.arange(0., 1., float(policy['threshold_grid_step'])):
            keep = probs >= tau
            recall = float(keep[pos].mean())
            recalls = {k: float(keep[mask & pos].mean()) for k, mask in groups.items()}
            if recall >= policy['overall_positive_recall'] and min(recalls.values()) >= policy['minimum_group_positive_recall']:
                candidates.append((float((~keep[neg]).mean()), float(tau), recall, recalls))
        deletion, tau, recall, recalls = max(candidates, key=lambda x: (x[0], x[1]))
        auroc = float(roc_auc_score(labels, probs))
        for field, v in (('threshold', tau), ('positive_recall', recall), ('weak_negative_deletion_rate', deletion), ('auroc', auroc)):
            if abs(r[field] - v) > 1e-10:
                raise ValueError('Prior selection does not match probabilities: ' + field)
        reports.append({'step': r['step'], 'checkpoint': str(checkpoint), 'threshold': tau,
                        'positive_recall': recall, 'group_positive_recall': recalls,
                        'weak_negative_deletion_rate': deletion, 'auroc': auroc, 'f1': r['f1'],
                        'minimum_group_recall': min(recalls.values()),
                        'weights_sha256': sha(checkpoint / 'model.safetensors')})
    if len(reports) != 19:
        raise ValueError('Require all 19 saved checkpoints')
    chosen = max(reports, key=lambda r: (r['weak_negative_deletion_rate'], r['positive_recall'], r['auroc'], -r['step']))
    if chosen['step'] != selection['selected']['step']:
        raise ValueError('Selected checkpoint differs')
    if sha(root / 'best/model.safetensors') != chosen['weights_sha256']:
        raise ValueError('best weights do not match selected checkpoint')
    output = {'status': 'eligible_for_gated_runtime_test', 'selection_dataset': 'validation only, not independent test',
              'rule': 'overall recall>=.98, each dataset/hop subgroup>=.95, maximize weak-negative deletion; tie by recall/AUROC/earlier step',
              'selected': chosen, 'n': 6000, 'checkpoint_count_verified': 19,
              'validation_sha256': sha(data), 'max_length': 2048, 'runtime_promoted': False,
              'no_model_calls': True}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
