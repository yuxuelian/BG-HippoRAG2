#!/usr/bin/env python3
"""Supervise build -> audit -> CUDA0 training/selection -> authorized v2 cleanup.

Never stop unrelated GPU jobs. v2 is deleted only after v3 is self-contained,
audited, trained, and all checkpoint selection artifacts have been verified.
"""
import argparse,importlib.util,json,os,shutil,subprocess,time,hashlib
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[3]
PY='/home/kaibo/miniconda3/envs/flagembedding/bin/python'


def main():
 p=argparse.ArgumentParser();p.add_argument('--delete-v2-after-success',action='store_true');a=p.parse_args()
 root=ROOT/'SEF/dataset/versions/v3';status=root/'pipeline-status.json'
 def report(stage,**kw):
  payload={'stage':stage,'updated_at':time.time(),**kw};tmp=status.with_suffix('.tmp');tmp.write_text(json.dumps(payload,indent=2));tmp.replace(status);print(json.dumps(payload),flush=True)
 try:
  while not (root/'pairs/manifest.json').exists():
   report('waiting_for_dataset_build')
   pid=int((root/'build.pid').read_text())
   try:cmd=Path(f'/proc/{pid}/cmdline').read_bytes()
   except OSError:raise RuntimeError('Dataset builder exited without complete manifest; inspect build.log')
   if b'03_build_balanced_v3.py' not in cmd:raise RuntimeError('Dataset builder PID no longer matches')
   time.sleep(30)
  report('auditing_dataset')
  subprocess.run(['/home/kaibo/miniconda3/bin/python',str(ROOT/'SEF/ft_script/dataset/04_audit_v3.py'),'--root',str(root)],cwd=ROOT,check=True)
  audit=json.loads((root/'audit.json').read_text());assert audit['status']=='passed'
  # Structural checks alone cannot certify the semantic quality of weak negatives.
  # Require a durable sampled-data review before automatically spending training compute.
  review_path=root/'sample-quality-review.json'
  while not review_path.exists():
   report('waiting_for_sample_quality_review',samples=str(root/'audit-samples.jsonl'));time.sleep(30)
  review=json.loads(review_path.read_text())
  if review.get('decision')!='approve_training':raise RuntimeError('Sample review did not approve training')
  # Make v3 self-contained before v2 deletion; do not hardlink a mutable Lite DB.
  dst=root/'gold_context_index';source=ROOT/'SEF/dataset/versions/v2/gold_context_index'
  if not dst.exists():
   shutil.copytree(source,dst)
   for name in ('gold_contexts.db','gold_contexts.jsonl','manifest.json'):
    assert hashlib.sha256((source/name).read_bytes()).digest()==hashlib.sha256((dst/name).read_bytes()).digest()
  while True:
   info=subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits','--id=0'],text=True)
   free=int(info.strip())
   if free>=10000:break
   report('waiting_for_cuda0',free_mib=free,required_free_mib=10000);time.sleep(60)
  report('training_cuda0')
  cfg=ROOT/'SEF/ft_script/bert_base/v3_train_config.yaml';spec=yaml.safe_load(cfg.read_text());output=Path(spec['training']['output_root'])/spec['training']['run_name']
  command=[PY,str(ROOT/'SEF/ft_script/bert_base/01_train.py'),'--config',str(cfg)]
  with (root/'training.log').open('a') as log:
   subprocess.run(command,cwd=ROOT,env=dict(os.environ,CUDA_VISIBLE_DEVICES='0'),stdout=log,stderr=subprocess.STDOUT,check=True)
  completed=json.loads((output/'completed.json').read_text());selection=json.loads((output/'checkpoint-selection.json').read_text())
  assert completed['status']=='complete' and selection['status']=='complete'
  chosen=selection['selected'];assert chosen['positive_recall']>=0.98 and min(chosen['group_positive_recall'].values())>=0.95
  assert (output/'best/model.safetensors').stat().st_size>1000000
  # Retain a small historical v2 metric/config summary without its model weights/data.
  old_outputs=ROOT/'SEF/outputs';archive={}
  for old in old_outputs.glob('*v2*'):
   archive[old.name]={}
   for name in ('run_manifest.json','metrics.json','completed.json'):
    if (old/name).exists():archive[old.name][name]=json.loads((old/name).read_text())
  (root/'v2-historical-summary.json').write_text(json.dumps(archive,indent=2))
  # Deployment moves to validated v3 files before any v2 checkpoint is removed.
  modulepath=ROOT/'experiment/shared/common_config/dcfrag_modules.yaml';modules=yaml.safe_load(modulepath.read_text())
  modules['modules']['sef']['checkpoint']=str(output/'best');modules['modules']['sef']['threshold']=chosen['threshold']
  modulepath.write_text(yaml.safe_dump(modules,sort_keys=False))
  removed=[]
  if a.delete_v2_after_success:
   # Abort cleanup if any process is still using a v2 inference checkpoint.
   for proc in Path('/proc').glob('[0-9]*'):
    try:cmd=(proc/'cmdline').read_bytes()
    except OSError:continue
    if b'sef_inference_service.py' in cmd and b'-v2-' in cmd:raise RuntimeError('v2 SEF service is still active; cleanup held')
   targets=[ROOT/'SEF/dataset/versions/v2']+list(old_outputs.glob('*v2*'))
   for target in targets:
    if target.exists():shutil.rmtree(target);removed.append(str(target))
  report('complete',audit_passed=True,selection=chosen,removed_v2_paths=removed,training_output=str(output),runtime_validation_pending=True)
 except Exception as exc:
  report('failed_or_held',error=repr(exc),v2_cleanup_not_guaranteed='Inspect removed_v2_paths; never infer success from partial artifacts');raise

if __name__=='__main__':main()
