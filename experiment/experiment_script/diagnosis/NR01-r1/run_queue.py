#!/usr/bin/env python3
"""Owned gate queue; start only our lazy SEF service if it expired."""
import json,subprocess,sys,time
from pathlib import Path
import requests
OWNER=Path(__file__).resolve().parents[1]
ROOT=next(p for p in OWNER.parents if (p/'SEF').is_dir())
CHECKPOINT=ROOT/'SEF/outputs/modernbert_base_weight1/dense/modernbert-base-v4-recall-seed42-weight1-b16a8/checkpoint-step-00001742'
def service():
    try:
        r=requests.get('http://127.0.0.1:12003/status',timeout=3)
        if r.status_code==200:
            if r.json()['checkpoint']!=str(CHECKPOINT):raise ValueError('Other SEF checkpoint owns port')
            return
    except requests.ConnectionError:pass
    with (OWNER/'logs/sef-service-queue.log').open('a') as f:
        p=subprocess.Popen(['/home/kaibo/miniconda3/envs/flagembedding/bin/python',str(OWNER/'scripts/sef_service.py'),'--checkpoint',str(CHECKPOINT),'--device','cuda:1','--batch-size','10','--batch-wait-ms','100','--idle-unload-seconds','120'],stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
    (OWNER/'logs/sef-service.pid').write_text(str(p.pid))
    for _ in range(20):
        try:
            if requests.get('http://127.0.0.1:12003/status',timeout=2).status_code==200:return
        except requests.ConnectionError:pass
        time.sleep(1)
    raise RuntimeError('SEF startup failed')
def main():
    for ds in ('hotpotqa','two_wiki','musique'):
        for n in (1,10,100):
            summary=OWNER/ds/f'summary-{n}.json'
            if not summary.exists():
                service();log=OWNER/'logs'/f'{ds}-{n}.log'
                with log.open('a') as f:code=subprocess.run([sys.executable,str(OWNER/'scripts/run_online.py'),'--dataset',ds,'--limit',str(n),'--workers','5'],stdout=f,stderr=subprocess.STDOUT).returncode
                if code:print('STOP protocol',ds,n,log,flush=True);return code
            s=json.loads(summary.read_text());print(ds,n,s['decision'],{k:(v['em'],v['f1'],v['rescue_rounds']) for k,v in s['arms'].items()},flush=True)
            if n>=10 and s['decision']!='passed':print('HOLD',ds,flush=True);break
    print('gates finished, no full authorization',flush=True);return 0
if __name__=='__main__':sys.exit(main())
