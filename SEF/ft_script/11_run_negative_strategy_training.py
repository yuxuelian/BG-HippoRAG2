#!/usr/bin/env python3
"""Matched negative-strategy training queue; default plan only, sequential CUDA0.

Config planner must verify identical positives/query splits before this queue.
Each arm trains from the SAME original BERT, never the other trained arm.
"""
import argparse,json,os,subprocess
from pathlib import Path
import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PY='/home/kaibo/miniconda3/envs/flagembedding/bin/python'


def main():
    p=argparse.ArgumentParser();p.add_argument('--config-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
    plan=json.loads((a.config_dir/'plan.json').read_text())
    if not plan.get('matched_positive_rows') or not plan.get('matched_query_split'):raise ValueError('Unverified matched data')
    configs={name:yaml.safe_load((a.config_dir/f'{name}.yaml').read_text()) for name in ('dense','random')}
    training={name:{k:v for k,v in c['training'].items() if k not in ('dataset_root','run_name')} for name,c in configs.items()}
    if training['dense']!=training['random'] or configs['dense']['selection']!=configs['random']['selection']:raise ValueError('Training conditions differ beyond negative strategy')
    print(json.dumps({'arms':2,'epochs_per_arm':configs['dense']['training']['epochs'],'same_base_model':configs['dense']['training']['base_model_path'],'selection_policy':configs['dense']['selection'],'sequential':True,'training_started':False},indent=2))
    if not a.execute:return
    if a.output.exists():raise FileExistsError('Choose fresh queue output')
    a.output.mkdir(parents=True);summary={}
    for name,cfg in configs.items():
        info=subprocess.check_output(['nvidia-smi','--id=0','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True)
        if int(info.strip())<10000:raise RuntimeError('Insufficient CUDA0 headroom; never stop unrelated jobs')
        with (a.output/f'{name}.log').open('w') as log:
            subprocess.run([PY,str(HERE/'03_train_sef_bert.py'),'--config',str((a.config_dir/f'{name}.yaml').resolve())],cwd=ROOT,env=dict(os.environ,CUDA_VISIBLE_DEVICES='0'),stdout=log,stderr=subprocess.STDOUT,check=True)
        result=Path(cfg['training']['output_root'])/cfg['training']['run_name'];completed=json.loads((result/'completed.json').read_text());selection=json.loads((result/'checkpoint-selection.json').read_text())
        if completed['status']!='complete' or selection['status']!='complete':raise ValueError('Incomplete arm')
        summary[name]={'output_root':str(result),'selected':selection['selected'],'policy':selection['policy'],'validation_selection_not_test':True}
        (a.output/'comparison.json').write_text(json.dumps(summary,indent=2))
    print(a.output/'comparison.json')
if __name__=='__main__':main()
