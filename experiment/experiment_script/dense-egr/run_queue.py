"""Serial Smoke-100 queue driver: per dataset native5 -> egr -> dense -> dense-egr.
Stops the whole queue on the first failed arm, per the fixed-gate protocol.
"""
import argparse,json,subprocess,sys
from pathlib import Path
from common import OUTPUT,SHARED,ARMS

def run(manifest,arm,stage,run_id,env):
 repo=Path(__file__).resolve().parents[3]
 cmd=[sys.executable,str(repo/'experiment/experiment_script/dense-egr/runtime.py'),'--manifest',str(manifest),'--arm',arm,'--stage',stage,'--run-id',run_id]
 print('RUN',cmd[-6:],flush=True)
 r=subprocess.run(cmd,cwd=repo,env=env)
 if r.returncode:raise SystemExit(f'arm failed: {arm} {stage} rc={r.returncode}')
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run-id',required=True);ap.add_argument('--datasets',nargs='+',default=['hotpotqa','two_wiki','musique']);ap.add_argument('--arms',nargs='+',default=['native5','egr','dense','dense-egr']);a=ap.parse_args()
 import os
 env=dict(os.environ)
 for dataset in a.datasets:
  manifest=OUTPUT/'site-manifests'/a.run_id/(dataset+'.json')
  assert manifest.is_file(),manifest
  for arm in a.arms:
   base=OUTPUT/a.run_id/dataset
   if arm!='native5':
    snapshot=OUTPUT/a.run_id/dataset/'native5'/'smoke-100'/'run-manifest.json'
    if not snapshot.is_file():raise SystemExit(f'missing native5 baseline for {dataset}')
   if not (OUTPUT/a.run_id/dataset/arm/'smoke-1'/'run-manifest.json').is_file():run(manifest,arm,'smoke-1',a.run_id,env)
   if not (OUTPUT/a.run_id/dataset/arm/'smoke-100'/'run-manifest.json').is_file():run(manifest,arm,'smoke-100',a.run_id,env)
   print('COMPLETE',dataset,arm,flush=True)
if __name__=='__main__':main()
