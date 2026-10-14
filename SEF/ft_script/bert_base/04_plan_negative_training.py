#!/usr/bin/env python3
"""Publish matched dense/random training configs; never launch training implicitly."""
import argparse,json
from pathlib import Path
import yaml
from sef_data_common import load_jsonl


def positive_map(path):
    return {r['pair_id']:r for r in load_jsonl(path) if r['label']==1}


def main():
    p=argparse.ArgumentParser();p.add_argument('--dense-root',type=Path,default=Path('SEF/dataset/versions/v3/pairs'));p.add_argument('--random-root',type=Path,required=True)
    p.add_argument('--base-config',type=Path,default=Path(__file__).with_name('v3_train_config.yaml'));p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise FileExistsError('Choose new config plan directory')
    for split in ('train','validation'):
        assert positive_map(a.dense_root/f'{split}.jsonl')==positive_map(a.random_root/f'{split}.jsonl')
        dense=load_jsonl(a.dense_root/f'{split}.jsonl');random=load_jsonl(a.random_root/f'{split}.jsonl')
        assert len(dense)==len(random)
        assert sorted((r['question_hash'],r['label'],r['pair_id']) for r in dense)==sorted((r['question_hash'],r['label'],r['pair_id']) for r in random)
    base=yaml.safe_load(a.base_config.read_text());a.output.mkdir(parents=True)
    for name,root in [('dense',a.dense_root),('random',a.random_root)]:
        cfg=json.loads(json.dumps(base));cfg['training']['dataset_root']=str(root.resolve());cfg['training']['run_name']=f"sef-v3-negative-control-{name}-seed{base['training']['seed']}"
        (a.output/f'{name}.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False))
    (a.output/'plan.json').write_text(json.dumps({'matched_positive_rows':True,'matched_query_split':True,'same_training_and_selection_policy':True,'single_variable':'negative mining strategy','model_calls':0,'training_started':False,'note':'Both arms must train with same initial BERT and seed; do not reuse another arm with changed source/model/loss. Dataset controls must be audited before explicit training.'},indent=2))
    print(a.output)
if __name__=='__main__':main()
