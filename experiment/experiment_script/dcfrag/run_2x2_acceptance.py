#!/usr/bin/env python3
"""Sequential-dataset 2x2 smoke gates; SEF arms consume matching read-only candidate snapshots."""
import argparse, datetime, hashlib, json, os, subprocess, sys, time
from pathlib import Path
import requests, yaml

ROOT=Path(__file__).resolve().parents[3]
PY=ROOT/'../..'  # all executable interpreter paths below are explicit
RUNNER=Path(__file__).with_name('run_end_to_end_full.py')
SCORER=Path(__file__).with_name('score_end_to_end_full.py')
RAG_PY='/home/kaibo/miniconda3/envs/dcf-rag/bin/python'
SEF_PY='/home/kaibo/miniconda3/envs/flagembedding/bin/python'
DATASETS=('hotpotqa','two_wiki','musique')
ARMS={'native20':(False,False),'native20-sef':(False,True),'dcd-all':(True,False),'dcd-sef':(True,True)}

def main():
 p=argparse.ArgumentParser();p.add_argument('--output-root',type=Path,required=True)
 p.add_argument('--stage',type=int,choices=(1,10,100,1000),default=None)
 p.add_argument('--workers',type=int,default=5,help='Query concurrency per dataset; operational only, successful items remain reusable.')
 p.add_argument('--authorized-full',action='store_true',help='Explicit human full-run authorization after audited smoke100.')
 p.add_argument('--min-available-memory-gib',type=float,default=6.0,help='Host memory admission threshold; 0 disables waiting only with explicit user acceptance of OOM risk.')
 p.add_argument('--authorized-smoke100-tradeoff',action='store_true',help='User-approved smoke100 characterization despite smoke10 quality regressions; not a quality promotion.')
 p.add_argument('--human-authorized-gate-skip',action='store_true',help='Explicit human authorization to omit smoke1/10; requires --stage 100 and --authorized-smoke100-tradeoff.')
 a=p.parse_args()
 if a.workers<1:raise ValueError('--workers must be positive')
 if a.authorized_smoke100_tradeoff and a.stage!=100:raise ValueError('Tradeoff authorization applies only to --stage 100')
 if a.stage==1000 and not a.authorized_full:raise ValueError('Full run requires explicit human authorization')
 if a.authorized_full and a.stage!=1000:raise ValueError('--authorized-full requires --stage 1000')
 if a.min_available_memory_gib<0:raise ValueError('Memory threshold must be nonnegative')
 if a.human_authorized_gate_skip and not (a.stage==100 and a.authorized_smoke100_tradeoff):raise ValueError('Gate skip requires scoped smoke100 tradeoff authorization')
 root=a.output_root.resolve();root.mkdir(parents=True,exist_ok=True)
 config=root/'configs';config.mkdir(exist_ok=True)
 common=ROOT/'experiment/shared/common_config/common_config.yaml'
 frozen_common=config/'common.yaml'
 if not frozen_common.exists():frozen_common.write_bytes(common.read_bytes())
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
 base=yaml.safe_load((ROOT/'experiment/shared/common_config/dcfrag_modules.yaml').read_text())
 for arm,(dcd,sef) in ARMS.items():
  spec=json.loads(json.dumps(base));spec['modules']['dcd']['enabled']=dcd;spec['modules']['sef']['enabled']=sef
  path=config/f'{arm}.yaml'
  if not path.exists():path.write_text(yaml.safe_dump(spec))
 frozen_sef=yaml.safe_load((config/'dcd-sef.yaml').read_text())['modules']['sef']
 ckpt=frozen_sef['checkpoint'];threshold=float(frozen_sef['threshold']);service_log=(root/'sef-service.log').open('a');env=dict(os.environ,PYTHONPATH=str(ROOT/'src'))
 if a.authorized_smoke100_tradeoff:
  if not a.human_authorized_gate_skip:
   for ds in DATASETS:
    for arm in ARMS:
     prior=json.loads((root/'smoke-10'/arm/ds/'offline-metrics.json').read_text())
     if prior['completed_items']!=10 or prior['failed_items']:raise RuntimeError('Requires completed 2x2 smoke10 outputs or explicit human gate-skip authorization')
  authorization={'stage':'smoke-100','requested_instances':1200,'goal':'Characterize context reduction versus answer-quality retention; slight decline may be acceptable, no numerical acceptance bound supplied','checkpoint':ckpt,'threshold':threshold,'human_authorized_gate_skip':a.human_authorized_gate_skip,'skipped_gates':['smoke-1','smoke-10'] if a.human_authorized_gate_skip else [],'authorization_instruction':'不需要执行 smoke-1 / smoke-10 直接执行smoke-100; 修改门禁规则; 启动','exploratory_threshold_change_after_smoke10':True,'runtime_gold_access':'none','full_run_authorized':False,'source_commit':commit}
  (root/'smoke100-tradeoff-authorization.json').write_text(json.dumps(authorization,indent=2))
 def ensure_service():
  try:
   status=requests.get('http://127.0.0.1:12003/status',timeout=3).json()
   if status.get('checkpoint')!=ckpt:raise RuntimeError('SEF checkpoint mismatch')
   return
  except requests.RequestException:pass
  subprocess.Popen([SEF_PY,str(ROOT/'SEF/ft_script/sef_inference_service.py'),'--checkpoint',ckpt,'--device','cuda:0'],cwd=ROOT,env=dict(os.environ,CUDA_VISIBLE_DEVICES='1'),stdout=service_log,stderr=subprocess.STDOUT,start_new_session=True)
  for _ in range(60):
   time.sleep(1)
   try:
    if requests.get('http://127.0.0.1:12003/status',timeout=3).json().get('checkpoint')==ckpt:return
   except requests.RequestException:pass
  raise RuntimeError('SEF service failed readiness on physical CUDA1')
 def run(cmd,path):
  with path.open('a') as log:subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
 def memory_preflight(stage,arm,ds):
  # Never load another dataset index while host memory is under pressure.
  # This is a conservative admission guard, not a verified peak-memory guarantee.
  while True:
   fields={line.split(':')[0]:int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.split(':')[0] in ('MemAvailable',)}
   available_gib=fields['MemAvailable']/1024**2
   if available_gib>=a.min_available_memory_gib:return
   (root/'queue-progress.json').write_text(json.dumps({'stage':stage,'arm':arm,'dataset':ds,'status':'waiting_for_memory','available_gib':available_gib,'minimum_available_gib':a.min_available_memory_gib,'updated_at':datetime.datetime.now().astimezone().isoformat()},indent=2))
   print(f'WAIT host MemAvailable={available_gib:.2f} GiB < {a.min_available_memory_gib} GiB; no index loaded',flush=True);time.sleep(30)
 def audit(out,arm,source=None):
  metrics=json.loads((out/'offline-metrics.json').read_text());contract=json.loads((out/'run-contract.json').read_text());items=list((out/'results').glob('*.json'))
  if metrics['completed_items']!=contract['limit'] or metrics['failed_items']:raise RuntimeError(f'incomplete gate: {out}')
  for path in items:
   x=json.loads(path.read_text());pre=x['pre_filter_context_count'];post=x['post_filter_context_count']
   assert pre-post==x['filtered_context_count'] and post==len(x['final_context_passage_keys']) and 1<=post<=pre<=20
   assert (x['config']['dcd_enabled'],x['config']['sef_enabled'])==ARMS[arm]
   if not ARMS[arm][0]:assert pre==20
   if ARMS[arm][1]:assert len(x['sef_scores'])==pre
   else:assert pre==post
   if source:
    original=json.loads((source/'results'/path.name).read_text());assert original['merged_passage_keys']==x['merged_passage_keys']
  return metrics
 try:
  for n in ((a.stage,) if a.stage else (1,10,100)):
   stage='full' if n==1000 else f'smoke-{n}';summaries={}
   for ds in DATASETS:
    summaries[ds]={}
    for arm in ('native20','native20-sef','dcd-all','dcd-sef'):
     sef=ARMS[arm][1];out=root/stage/arm/ds;out.mkdir(parents=True,exist_ok=True)
     source=(root/stage/('dcd-all' if ARMS[arm][0] else 'native20')/ds) if sef else None
     memory_preflight(stage,arm,ds)
     if sef:ensure_service()
     cmd=[RAG_PY,str(RUNNER),'--dataset',ds,'--output-dir',str(out),'--workers',str(a.workers),'--limit',str(n),'--execution-mode','resume','--module-config',str(config/f'{arm}.yaml'),'--config',str(frozen_common)]
     if source:cmd+=['--candidate-snapshot-dir',str(source)]
     (root/'queue-progress.json').write_text(json.dumps({'stage':stage,'arm':arm,'dataset':ds,'status':'running','updated_at':datetime.datetime.now().astimezone().isoformat()},indent=2))
     print(f'RUN {stage} {arm} {ds}',flush=True);run(cmd,out/'run.log')
     run([RAG_PY,str(SCORER),'--dataset',ds,'--run-dir',str(out)],out/'score.log')
     m=audit(out,arm,source);summaries[ds][arm]=m
     register=ROOT/'docs/rag-experiment-metrics-register.md';register.parent.mkdir(exist_ok=True)
     with register.open('a') as f:
      f.write(f'\n| {datetime.datetime.now().astimezone().isoformat()} | paired-2x2-{arm}-{ds} | {stage} | {n}/{n} | {out}/offline-metrics.json | {out} | {commit} | wiring/accounting passed; quality pending |\n')
   compact={ds:{arm:{'answer':m['answer_metrics'],'final_context':m['retrieval_metrics']['final_context'],'context':m['resource_metrics']['context']} for arm,m in arms.items()} for ds,arms in summaries.items()}
   (root/f'{stage}-summary.json').write_text(json.dumps(compact,indent=2))
   if n>=10:
    regressions=[]
    for ds in DATASETS:
     for arm,source in [('native20-sef','native20'),('dcd-sef','dcd-all')]:
      m,b=summaries[ds][arm],summaries[ds][source]
      if m['answer_metrics']['token_f1']<b['answer_metrics']['token_f1']-1e-9 or m['retrieval_metrics']['final_context']['evidence_recall']<b['retrieval_metrics']['final_context']['evidence_recall']-1e-9:regressions.append(f'{ds}:{arm} vs {source}')
    if regressions and not (a.authorized_smoke100_tradeoff or a.authorized_full):
     (root/'stop.json').write_text(json.dumps({'stage':stage,'status':'hold_for_per_item_diagnosis','regressions':regressions},indent=2));print('STOP: quality regressions require per-item audit',regressions,flush=True);return
  (root/'acceptance-completed.json').write_text(json.dumps({'status':'full_characterization_completed' if a.authorized_full else ('smoke100_characterization_completed' if a.authorized_smoke100_tradeoff else 'smoke100_completed'),'full_run_started':a.authorized_full,'quality_promoted':False,'user_authorized_tradeoff_characterization':a.authorized_smoke100_tradeoff or a.authorized_full}))
 except Exception as exc:
  (root/'interrupted.json').write_text(json.dumps({'error':repr(exc),'time':time.time()}));raise
if __name__=='__main__':main()
