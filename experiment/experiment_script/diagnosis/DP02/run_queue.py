#!/usr/bin/env python3
"""DP02 authorized three datasets first1/10 only; never auto100 external calls."""
import json,subprocess,sys
from pathlib import Path
OWNER=Path(__file__).resolve().parents[1]
def main():
    for ds in ('hotpotqa','two_wiki','musique'):
        for n in (1,10):
            log=OWNER/'logs'/f'{ds}-{n}.log';log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a') as f:code=subprocess.run([sys.executable,str(OWNER/'scripts/run_online.py'),'--dataset',ds,'--limit',str(n),'--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
            if code:print('STOP protocol',ds,n,log,flush=True);return code
            s=json.loads((OWNER/ds/f'summary-{n}.json').read_text());print(ds,n,s['decision'],{k:(v['em'],v['f1'],v['rescue_rounds']) for k,v in s['arms'].items()},'planner_new',s['planner_new_calls'],flush=True)
    print('DP02 30-question validation complete; expansion needs new external budget approval',flush=True);return 0
if __name__=='__main__':sys.exit(main())
