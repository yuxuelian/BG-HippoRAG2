#!/usr/bin/env python3
"""Select an already evaluated control checkpoint at0.2, no training/model load.

Never changes deployment YAML or overwrites best/. If recall guards fail, emit
held status and do not promote a diagnostic fallback checkpoint.
"""
import argparse,json
from pathlib import Path


def select(reports):
    eligible=[r for r in reports if r['fixed_threshold_02']['criteria_met']]
    if not eligible:return None
    return max(eligible,key=lambda r:(r['fixed_threshold_02']['weak_negative_deletion_rate'],
               r['fixed_threshold_02']['positive_recall'],r['auroc'],-r['step']))


def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise FileExistsError('Preserve prior selection')
    completed=json.loads((a.run_dir/'completed.json').read_text())
    if completed['status']!='complete':raise ValueError('Training incomplete')
    selection=json.loads((a.run_dir/'checkpoint-selection.json').read_text());chosen=select(selection['all_checkpoints'])
    if chosen is not None:
        metrics=chosen['fixed_threshold_02']
        if metrics['positive_recall']<.98 or min(metrics['group_positive_recall'].values())<.95:
            raise ValueError('Invalid criteria flag')
        if not (Path(chosen['checkpoint'])/'model.safetensors').exists():raise FileNotFoundError('Selected weights absent')
    result={'status':'eligible_for_smoke' if chosen else 'hold_no_feasible_checkpoint',
            'threshold':.2,'selected':chosen,'selection_dataset':'validation; not independent test',
            'runtime_promoted':False,'same_policy_as_dense':'recall>=.98, min group>=.95; maximize deletion, then recall/AUROC/earlier step',
            'source_selection':str((a.run_dir/'checkpoint-selection.json').resolve())}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2));print(a.output)
    if chosen is None:raise SystemExit('No feasible Random-SEF at fixed0.2; hold, do not tune on test')


if __name__=='__main__':main()
