#!/usr/bin/env python3
"""DSRR03-think gated queue: three datasets x canonical1/10/100. No full1000."""
import json,subprocess,sys
from pathlib import Path
OWNER=Path(__file__).resolve().parents[1]
def main():
    for ds in ('hotpotqa','two_wiki','musique'):
        for n in (1,10,100):
            with (OWNER/'logs'/f'{ds}-{n}.log').open('a') as f:
                code=subprocess.run([sys.executable,str(OWNER/'scripts/run_online.py'),'--dataset',ds,'--limit',str(n),'--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
            if code:print('STOP protocol',ds,n,flush=True);return code
            s=json.loads((OWNER/ds/f'summary-{n}.json').read_text())
            print(ds,n,s['decision'],{k:(v['em'],v['f1']) for k,v in s['arms'].items()},'planner_calls',s['planner_calls'],'planner_tok',s['planner_usage']['total_tokens'],flush=True)
            if n>=10 and s['decision']!='passed':print('HOLD',ds,'no100',flush=True);break
    print('DSRR03-think 3x100 complete; no full approval',flush=True);return 0
if __name__=='__main__':sys.exit(main())
