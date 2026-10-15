#!/usr/bin/env python3
"""Wait for D01 service workload, then serial datasets and fixed-prefix gates."""
import json,subprocess,sys,time
from pathlib import Path
OWNER=Path(__file__).resolve().parent.parent

def main():
    while True:
        processes=subprocess.check_output(['ps','-eo','args'],text=True).splitlines()
        busy=any('D01/full-scripts/run_diagnosis.py' in s and not s.startswith(('bash ','timeout ')) for s in processes)
        if not busy:break
        print('waiting for D01 to release shared model-service workload',flush=True);time.sleep(30)
    for ds in ('hotpotqa','two_wiki','musique'):
        for n in (1,10,100):
            log=OWNER/'logs'/f'{ds}-{n}.log';log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a') as f:code=subprocess.run([sys.executable,str(Path(__file__).with_name('run_iterative.py')),'--dataset',ds,'--limit',str(n),'--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
            if code:print('protocol failure',ds,n,log,flush=True);return code
            s=json.loads((OWNER/ds/f'summary-{n}.json').read_text())
            print(ds,n,'EM/F1',s['iterative']['em'],s['iterative']['f1'],'delta',s['delta_f1_pp'],s['decision'],flush=True)
            if n==1 and s['decision']=='wiring_no_activation':
                print('first item had no compatible bridge; inspect trace; smoke10 needed to diagnose coverage',flush=True)
            if n>=10 and s['decision']!='passed':
                print('HOLD dataset, inspect paired audit; no smoke100',ds,flush=True);break
    print('D02 gates ended; no full authorization or promotion',flush=True);return 0

if __name__=='__main__':sys.exit(main())
