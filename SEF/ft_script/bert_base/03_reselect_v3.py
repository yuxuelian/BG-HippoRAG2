#!/usr/bin/env python3
"""Re-run post-training checkpoint selection without rerunning optimization."""
import json,os
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[3]
os.environ['CUDA_VISIBLE_DEVICES']='0'
import torch
from transformers import AutoModelForSequenceClassification,AutoTokenizer
from torch.utils.data import DataLoader
from sef_recall_selection import select_all,load_bert_state
import importlib.util


def main():
 cfg=yaml.safe_load((ROOT/'SEF/ft_script/bert_base/v3_train_config.yaml').read_text());s=cfg['training'];out=Path(s['output_root'])/s['run_name']
 spec=importlib.util.spec_from_file_location('trainer',ROOT/'SEF/ft_script/bert_base/01_train.py');trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer)
 metrics=json.loads((out/'metrics.json').read_text());assert metrics['latest_epoch']==s['epochs'] and metrics['global_update_step']==5064
 rows=trainer.load_rows(Path(s['dataset_root'])/'validation.jsonl');assert len(rows)==6000
 tokenizer=AutoTokenizer.from_pretrained(s['base_model_path'],local_files_only=True)
 model=AutoModelForSequenceClassification.from_pretrained(s['base_model_path'],num_labels=2,local_files_only=True).to('cuda:0')
 loader=DataLoader(trainer.PairDataset(rows),batch_size=s['eval_batch_size'],shuffle=False,num_workers=0,collate_fn=trainer.make_collator(tokenizer,s['max_length']))
 result=select_all(model,tokenizer,rows,loader,out,torch.device('cuda:0'),cfg['selection'])
 candidates=result['all_checkpoints'];eligible=[r for r in candidates if r['fixed_threshold_02']['criteria_met']]
 if eligible:
  chosen=max(eligible,key=lambda r:(r['fixed_threshold_02']['weak_negative_deletion_rate'],r['fixed_threshold_02']['positive_recall'],r['auroc'],-r['step']))
  reason='max weak-negative deletion subject to original recall guards at user-fixed threshold 0.2'
 else:
  chosen=max(candidates,key=lambda r:(min(r['fixed_threshold_02']['group_positive_recall'].values()),r['fixed_threshold_02']['positive_recall'],r['fixed_threshold_02']['weak_negative_deletion_rate']))
  reason='No checkpoint meets recall guards at threshold 0.2; diagnostic best minimum-group recall only, NOT criterion pass'
 model.load_state_dict(load_bert_state(Path(chosen['checkpoint'])));model.save_pretrained(out/'best');tokenizer.save_pretrained(out/'best')
 deployment={'selected':chosen,'threshold':0.2,'selection_reason':reason,'criteria_met':bool(eligible),'validation_only':True,'runtime_quality_verified':False}
 (out/'deployment-selection-02.json').write_text(json.dumps(deployment,indent=2))
 # HF deployment best is not a training-resume checkpoint. Remove stale epoch-F1 state.
 (out/'best/trainer_state.pt').unlink(missing_ok=True)
 trainer.atomic_json(out/'completed.json',{'status':'complete','total_epochs':s['epochs'],'global_update_step':5064,'best_validation_f1':metrics['best_f1'],'epochs':metrics['epochs'],'checkpoint_selection_completed':True,'deployment_threshold':0.2})
 print('DEPLOYMENT '+json.dumps(deployment),flush=True)

if __name__=='__main__':main()
