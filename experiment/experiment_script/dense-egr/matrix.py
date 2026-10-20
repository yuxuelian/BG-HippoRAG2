"""Generate a non-executing, explicit experiment queue for site registration.
Each entry is an independent candidate; unsupported controls are marked blocked,
never silently substituted with EGR or native QA.
"""
import argparse
from common import plan,OUTPUT,atomic,DATASETS

def queue():
 rows=[]
 for dataset in DATASETS:
  for arm in ['native5','dense','egr','dense-egr']:
   rows.append(dict(experiment='main' if arm=='dense-egr' else 'control',dataset=dataset,arm=arm,implementation='runtime.py',gates=['smoke-1','smoke-100','approval','full']))
 for arm in ['native5','dense','egr','dense-egr']:rows.append(dict(experiment='ablation',dataset='hotpotqa',arm=arm,implementation='runtime.py'))
 for dataset in DATASETS:
  for arm in ['egr-no-retrieval','full-chain']:
   rows.append(dict(experiment='reasoning',dataset=dataset,arm=arm,implementation=('runtime.py' if arm in ['egr-no-retrieval','full-chain'] else None),status=('implemented_control' if arm in ['egr-no-retrieval','full-chain'] else 'requires_frozen_adapter'),prohibit_substitution=True))
  for factor,values in plan()['experiments']['sensitivity'].items():
   for value in values:rows.append(dict(experiment='sensitivity',dataset=dataset,factor=factor,value=value,status='implemented_parameter_requires_frozen_candidate',implementation='runtime.py',fixed_other_factors=True))
 return rows
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args();out=OUTPUT/'design'/a.name/'queue.json';out.resolve().relative_to(OUTPUT.resolve());assert not out.exists();atomic(out,queue());print(out)
