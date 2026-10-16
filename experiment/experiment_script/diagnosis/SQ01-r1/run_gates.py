#!/usr/bin/env python3
import json,subprocess,sys
from pathlib import Path
OWNER=Path(__file__).resolve().parent.parent

def main():
    for ds in ('hotpotqa','two_wiki','musique'):
        for n in (1,10,100):
            log=OWNER/'logs'/f'{ds}-{n}.log';log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a') as f:code=subprocess.run([sys.executable,str(Path(__file__).with_name('run_sequential.py')),'--dataset',ds,'--limit',str(n),'--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
            if code:print('PROTOCOL STOP',ds,n,log,flush=True);return code
            s=json.loads((OWNER/ds/f'summary-{n}.json').read_text())
            print(ds,n,'EM/F1',s['sequential']['em'],s['sequential']['f1'],'deltaF1',s['delta_f1_pp'],'completed/fallback',s['completed_sequential'],s['fallback_count'],s['decision'],flush=True)
            if n>=10 and s['decision']!='passed':print('HOLD',ds,'no100; inspect paired audit',flush=True);break
    print('SQ01 gates ended; full requires explicit approval',flush=True);return 0
if __name__=='__main__':sys.exit(main())
