#!/usr/bin/env python3
"""Run six sensitivity QA arms independently; failures never halt later arms."""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
from budget_control_runtime import ROOT,atomic
V=('native10-raw10-dense10','native10-raw20-dense10','native10-raw30-dense10','native10-raw50-dense10','native5-raw30-dense15','native15-raw30-dense5')
def main():
 p=argparse.ArgumentParser();p.add_argument('--snapshot-dir',type=Path,required=True);p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=8);p.add_argument('--execute',action='store_true');a=p.parse_args()
 print(json.dumps({'variants':V,'n':1000,'workers':a.workers,'policy':'independent arm continuation; failed items written then deferred, never stop next variant'},indent=2))
 if not a.execute:return
 a.output.mkdir(parents=True,exist_ok=True);state={'status':'running','completed':[],'incomplete':[]};py='/home/kaibo/miniconda3/envs/dcf-rag/bin/python';env=dict(os.environ,PYTHONPATH=str(ROOT/'src'))
 for v in V:
  run=a.output/'qa'/v
  with (a.output/f'{v}.log').open('a') as log:
   rc=subprocess.run([py,str(Path(__file__).with_name('12_replay_sensitivity_qa.py')),'--dataset','two_wiki','--snapshot-dir',str(a.snapshot_dir),'--variant',v,'--config',str(a.config),'--workers',str(a.workers),'--output',str(run),'--execute'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
   if (run/'closed.json').exists():
    score=subprocess.run([py,str(Path(__file__).with_name('02_score_end_to_end.py')),'--dataset','two_wiki','--run-dir',str(run)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    state['completed'].append({'variant':v,'score_returncode':score})
   else:state['incomplete'].append({'variant':v,'returncode':rc,'missing':1000-len(list((run/'results').glob('*.json')))})
  atomic(a.output/'queue.json',state)
 state['status']='complete' if not state['incomplete'] else 'completed_with_deferred_failures';atomic(a.output/'queue.json',state)
if __name__=='__main__':main()
