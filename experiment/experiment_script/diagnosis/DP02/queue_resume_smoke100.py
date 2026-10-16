#!/usr/bin/env python3
"""Approved DP02 smoke100 only, datasets serial, no full launch."""
from pathlib import Path
import json,subprocess,sys
OWNER=Path(__file__).resolve().parents[1]
def main():
    for ds in ('hotpotqa','two_wiki','musique'):
        log=OWNER/'logs'/f'{ds}-100.log'
        with log.open('a') as f:code=subprocess.run([sys.executable,str(OWNER/'resume100-scripts/resume_smoke100.py'),'--dataset',ds,'--limit','100','--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
        if code:print('STOP protocol',ds,log,flush=True);return code
        s=json.loads((OWNER/ds/'summary-100.json').read_text())
        print('COMPLETE',ds,s['decision'],{k:(v['em'],v['f1'],v['rescue_rounds']) for k,v in s['arms'].items()},flush=True)
    print('DP02 smoke100 complete; full requires separate approval',flush=True);return 0
if __name__=='__main__':sys.exit(main())
