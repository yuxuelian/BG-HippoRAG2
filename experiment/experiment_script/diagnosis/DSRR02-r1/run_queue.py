#!/usr/bin/env python3
"""Wait for old online queue to exit before using shared services/index memory."""
import json,subprocess,sys,time
from pathlib import Path
OWNER=Path(__file__).resolve().parents[1]
ROOT=next(p for p in OWNER.parents if (p/'SEF').is_dir())
def main():
    old=ROOT/'experiment/experiment_results/diagnosis/DP02'
    while True:
        processes=subprocess.check_output(['ps','-eo','args'],text=True).splitlines()
        busy=any('DP02/resume100-' in s and 'python' in s for s in processes)
        if not busy:break
        print('Waiting for DP02 and dataset index release',flush=True);time.sleep(30)
    if not all((old/d/'summary-10.json').exists() for d in ('hotpotqa','two_wiki','musique')):
        print('STOP: prior complete smoke10 missing',flush=True);return 1
    print('Use only complete old stages; unavailable100 skipped, no external plan calls',flush=True)
    collector=OWNER/'analysis/collect_previous.py'
    if collector.exists():
        if subprocess.run([sys.executable,str(collector)]).returncode:return 1
    for ds in ('hotpotqa','two_wiki','musique'):
        for n in (1,10,100):
            if not (old/ds/f'summary-{n}.json').exists():
                print('SKIP unavailable old stage',ds,n,'no external request',flush=True);break
            log=OWNER/'logs'/f'{ds}-{n}.log'
            with log.open('a') as f:code=subprocess.run([sys.executable,str(OWNER/'scripts/run_online.py'),'--dataset',ds,'--limit',str(n),'--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
            if code:print('STOP protocol',ds,n,log,flush=True);return code
            s=json.loads((OWNER/ds/f'summary-{n}.json').read_text());print(ds,n,s['decision'],{k:(a['em'],a['f1']) for k,a in s['arms'].items()},flush=True)
            analyzer=OWNER/'analysis/audit_components.py'
            if analyzer.exists():
                if subprocess.run([sys.executable,str(analyzer)]).returncode:return 1
            if n>=10 and s['decision']!='passed':print('HOLD',ds,'no100, inspect trace',flush=True);break
    print('DSRR component gates complete; no full approval',flush=True);return 0
if __name__=='__main__':sys.exit(main())
