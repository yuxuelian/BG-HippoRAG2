#!/usr/bin/env python3
"""Resume only missing/explicitly approved failed items; retain completed work."""
import json,subprocess,sys
from pathlib import Path
OWNER=Path(__file__).resolve().parents[1]
def main():
 for ds in ('hotpotqa','two_wiki','musique'):
  for n in (1,10,100):
   p=OWNER/ds/f'summary-{n}.json'
   if p.exists():
    s=json.loads(p.read_text())
    if s.get('completed')==n and s.get('failed')==0:
     print('reuse stage',ds,n,flush=True)
     if n>=10 and s['decision']!='passed':break
     continue
   log=OWNER/'logs'/f'{ds}-{n}-resume.log'
   with log.open('a') as f:
    code=subprocess.run([sys.executable,str(OWNER/'resume-scripts/resume_online.py'),'--dataset',ds,'--limit',str(n),'--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
   if code:print('STOP protocol',ds,n,log,flush=True);return code
   s=json.loads(p.read_text());print('stage',ds,n,'completed/failed',s['completed'],s['failed'],'decision',s['decision'],flush=True)
   if n>=10 and s['decision']!='passed':
    print('HOLD',ds,'no larger gate',flush=True);break
 print('Resume queue finished; no full1000',flush=True);return 0
if __name__=='__main__':sys.exit(main())
