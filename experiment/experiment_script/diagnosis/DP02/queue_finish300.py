#!/usr/bin/env python3
"""Complete old DSRR three canonical100 splits, no new DSRR-v2 route."""
import json,subprocess,sys
from pathlib import Path
OWNER=Path(__file__).resolve().parents[1]
def main():
    for ds in ('hotpotqa','two_wiki','musique'):
        summary=OWNER/ds/'summary-100.json'
        if not summary.exists():
            log=OWNER/'logs'/f'{ds}-finish300.log'
            with log.open('a') as f:code=subprocess.run([sys.executable,str(OWNER/'finish300-scripts/finish_300.py'),'--dataset',ds,'--limit','100','--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
            if code:print('STOP protocol',ds,log,flush=True);return code
        s=json.loads(summary.read_text());print('COMPLETE',ds,{k:(v['em'],v['f1']) for k,v in s['arms'].items()},flush=True)
    print('Old DSRR300=3x100 complete; no1000 approval',flush=True);return 0
if __name__=='__main__':sys.exit(main())
