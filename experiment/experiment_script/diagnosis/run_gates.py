#!/usr/bin/env python3
"""Serial dataset gate queue. Full is never launched by this script."""
import json
from pathlib import Path
import subprocess
import sys

OWNER=Path(__file__).resolve().parent.parent

def main():
    script=Path(__file__).with_name('run_diagnosis.py')
    for n in (1,10,100):
        for ds in ('hotpotqa','two_wiki','musique'):
            log=OWNER/'logs'/f'{ds}-smoke-{n}.log';log.parent.mkdir(parents=True,exist_ok=True)
            cmd=[sys.executable,str(script),'--dataset',ds,'--limit',str(n),'--workers','5']
            with log.open('a') as f:
                proc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
            if proc.returncode:
                print('STOP protocol failure',ds,n,log,flush=True);return proc.returncode
            s=json.loads((OWNER/ds/f'summary-{n}.json').read_text())
            compact={a:{k:r[k] for k in ('em','f1','fcr','delta_f1_pp','avg_k','avg_final_prompt_tokens','gate_decision')} for a,r in s['arms'].items()}
            print(ds,n,json.dumps(compact),flush=True)
    print('smoke100 complete for eligible arms; full requires human approval',flush=True)
    return 0

if __name__=='__main__':sys.exit(main())
