#!/usr/bin/env python3
"""Four old-DSRR arms; item/arm/dataset failures are visible and do not kill the queue."""
from pathlib import Path
import json,subprocess,sys
OWNER=Path(__file__).resolve().parents[1]
def status(value):
 path=OWNER/'queue-status.json';tmp=path.with_suffix('.json.tmp');tmp.write_text(json.dumps(value,indent=2)+'\n');tmp.replace(path)
def main():
 auth=json.loads((OWNER/'OLD_DSRR_FULL_AUTHORIZATION.json').read_text())
 if not auth.get('approved'):raise ValueError('Old DSRR approval missing')
 total_failed=0;errors=[]
 for ds in ('hotpotqa','two_wiki','musique'):
  log=OWNER/'logs'/f'{ds}-old-dsrr-full.log';log.parent.mkdir(parents=True,exist_ok=True)
  status({'status':'running','dataset':ds,'workers':8,'log':str(log)})
  try:
   cmd=[sys.executable,str(OWNER/'old-dsrr-scripts/old_dsrr_dataset.py'),'--dataset',ds,'--workers','8']
   with log.open('a') as stream:code=subprocess.run(cmd,stdout=stream,stderr=subprocess.STDOUT).returncode
   if code:errors.append({'dataset':ds,'exit_code':code,'log':str(log)})
   for condition in ('C001','C101','C011','C111'):
    p=OWNER/'old-dsrr-full'/ds/condition/'summary-1000.json'
    if not p.exists():errors.append({'dataset':ds,'condition':condition,'error':'summary missing'});continue
    summary=json.loads(p.read_text());total_failed+=summary['failed']
    if summary['completed']+summary['failed']!=1000:errors.append({'dataset':ds,'condition':condition,'error':'unaccounted items'})
   print('DATASET_ATTEMPT_FINISHED',ds,'exit',code,flush=True)
  except Exception as error:
   errors.append({'dataset':ds,'error':repr(error)})
   print('DATASET_ERROR_CONTINUE',ds,repr(error),flush=True)
 status({'status':'finished_with_errors' if errors or total_failed else 'completed','failed_items':total_failed,'queue_errors':errors,'datasets':3,'conditions':4,'questions_per_condition':1000})
 print('QUEUE_FINISHED','failed_items',total_failed,'errors',errors,flush=True)
 return 0
if __name__=='__main__':sys.exit(main())
