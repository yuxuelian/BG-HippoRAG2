#!/usr/bin/env python3
"""Threshold full with automatic compatible-prefix discovery and .20 main reuse."""
import argparse,json,os,subprocess,sys
from pathlib import Path
from budget_control_runtime import ROOT,atomic

def prefix(root,dataset,family):
 hits=[]
 for p in root.glob('*/tau-0.05/run-contract.json'):
  c=json.loads(p.read_text())
  if c['dataset']!=dataset or c['limit']!=100:continue
  row=json.loads(next((p.parent/'results').glob('*.json')).read_text())
  if bool(row['config']['dcd_enabled'])==(family=='dcd'):hits.append(p.parent.parent)
 if len(hits)!=1:raise ValueError(f'Expected one prefix, got {hits}')
 return hits[0]
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=8);p.add_argument('--execute',action='store_true');a=p.parse_args()
 v2=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/sef-threshold-sensitivity-v2';mainroot=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1';out=a.output.resolve()
 print(json.dumps({'new_qa_calls':21600,'reuse_v2_prefix':2400,'reuse_main_tau02':6000,'workers':a.workers,'thresholds_new':[.05,.1,.3,.5],'threshold_reused':.2},indent=2))
 if not a.execute:return
 if out.exists():raise FileExistsError('Fresh output required')
 out.mkdir(parents=True);cfg=mainroot/'configs/common.yaml';state={'status':'running','completed':[],'failed':[],'workers':a.workers}
 atomic(out/'authorization.json',{'instruction':'execute full without duplicate .2','reuse':{'tau02':'matching main2x2 full','other':'verified v2 first100'},'new_qa_calls':21600})
 env=dict(os.environ,PYTHONPATH=str(ROOT/'src'));py='/home/kaibo/miniconda3/envs/dcf-rag/bin/python'
 for ds in ('hotpotqa','two_wiki','musique'):
  for family,arm in [('native','native20-sef'),('dcd','dcd-sef')]:
   key=f'{family}/{ds}';state['current']=key;atomic(out/'queue.json',state)
   try:
    reuse=prefix(v2,ds,family);target=out/f'{family}-{ds}'
    cmd=[py,str(Path(__file__).with_name('31_replay_sef_threshold_sensitivity.py')),'--dataset',ds,'--source-dir',str(mainroot/'full'/arm/ds),'--output',str(target),'--reuse-root',str(reuse),'--limit','1000','--thresholds','.05','.10','.30','.50','--workers',str(a.workers),'--config',str(cfg),'--execute']
    with (out/f'{family}-{ds}.log').open('a') as log:subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    for q in target.glob('tau-*'):
     with (out/f'{family}-{ds}.log').open('a') as log:subprocess.run([py,str(Path(__file__).with_name('02_score_end_to_end.py')),'--dataset',ds,'--run-dir',str(q)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    state['completed'].append(key)
   except Exception as e:state['failed'].append({'arm':key,'error':repr(e)})
   atomic(out/'queue.json',state)
 if not state['failed']:
  subprocess.run([py,str(Path(__file__).with_name('32_collect_threshold_sensitivity.py')),'--root',str(out),'--main-root',str(mainroot),'--output',str(out/'threshold-full-summary.json')],cwd=ROOT,env=env,check=True)
 state['status']='complete_needs_audit' if not state['failed'] else 'partial_failure';atomic(out/'queue.json',state)
if __name__=='__main__':main()
