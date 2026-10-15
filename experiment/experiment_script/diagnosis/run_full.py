#!/usr/bin/env python3
"""Authorized full descriptive matrix, including previously held arms."""
from pathlib import Path
import json
import subprocess
import sys

OWNER=Path(__file__).resolve().parent.parent

def main():
    auth=OWNER/'FULL_AUTHORIZATION.json'
    if not auth.exists():raise ValueError('Missing full authorization')
    for ds in ('hotpotqa','two_wiki','musique'):
        log=OWNER/'logs'/f'{ds}-full.log'
        cmd=[sys.executable,str(Path(__file__).with_name('run_diagnosis.py')),'--dataset',ds,'--limit','1000','--workers','5','--full-authorization',str(auth)]
        with log.open('a') as f:
            code=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
        if code:
            print('STOP protocol failure',ds,log,flush=True);return code
        summary=json.loads((OWNER/ds/'summary-1000.json').read_text())
        if len(summary['arms'])!=7:raise ValueError('Incomplete full condition matrix')
        print('FULL COMPLETE',ds,{a:(r['em'],r['f1'],r['fcr']) for a,r in summary['arms'].items()},flush=True)
    analysis=OWNER/'analysis/analyze_diagnosis_full.py'
    if analysis.exists():
        code=subprocess.run([sys.executable,str(analysis)]).returncode
        if code:return code
    print('All datasets x all 7 arms completed. Diagnostic hold, no automatic promotion.',flush=True)
    return 0

if __name__=='__main__':sys.exit(main())
