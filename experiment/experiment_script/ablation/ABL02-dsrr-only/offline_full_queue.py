#!/usr/bin/env python3
"""Authorized full eight-arm queue: datasets serial, stop on live protocol failure."""
from pathlib import Path
import json,subprocess,sys
OWNER=Path(__file__).resolve().parents[1]
def main():
 auth=json.loads((OWNER/'AUTHORIZATION.json').read_text())
 if not auth.get('approved') or auth.get('max_new_external_calls')!=3000:raise ValueError('Full authorization missing')
 total_failed=0
 for ds in ('hotpotqa','two_wiki','musique'):
  log=OWNER/'logs'/f'{ds}-offline-full.log';log.parent.mkdir(parents=True,exist_ok=True)
  cmd=[sys.executable,str(OWNER/'offline-full-scripts/offline_full_dataset.py'),'--dataset',ds,'--workers','5']
  (OWNER/'queue-status.json').write_text(json.dumps({'status':'running','dataset':ds,'log':str(log)},indent=2)+'\n')
  with log.open('a') as f:code=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
  if code:
   (OWNER/'queue-status.json').write_text(json.dumps({'status':'interrupted','dataset':ds,'exit_code':code,'log':str(log)},indent=2)+'\n')
   print('STOP protocol',ds,log,flush=True);return code
  summaries=[OWNER/'offline-full'/ds/c/'summary-1000.json' for c in ('C001','C101','C011','C111')]
  if not all(p.exists() and sum(json.loads(p.read_text())[k] for k in ('completed','failed'))==1000 for p in summaries):raise ValueError('Unaccounted dataset matrix')
  total_failed+=sum(json.loads(p.read_text())['failed'] for p in summaries)
  print('DATASET COMPLETE',ds,'4x1000',flush=True)
 (OWNER/'queue-status.json').write_text(json.dumps({'status':'completed_with_failures' if total_failed else 'completed','failed':total_failed,'datasets':3,'conditions':4,'questions_per_condition':1000},indent=2)+'\n')
 print('Full12k conditions accounted; failed',total_failed,'audit and provenance review required before any comparison',flush=True);return 0
if __name__=='__main__':sys.exit(main())
