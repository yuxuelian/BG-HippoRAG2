#!/usr/bin/env python3
"""Finish active frozen arm before replacing a paused idle queue controller."""
import json,os,signal,subprocess,time
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
r=ROOT/'experiment/experiment_results/unified-qa-full-01'
s=json.loads((r/'status.before-scope-reduction.json').read_text());pid=s['pid']
while True:
    children=[]
    for p in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields=p.read_text().rsplit(')',1)[1].split()
            if int(fields[1])==pid and fields[0]!='Z':children.append(p)
        except (FileNotFoundError,ProcessLookupError,PermissionError):pass
    if not children:break
    time.sleep(5)
ds,arm=s['current'].split('/');summary=r/ds/arm/'summary-1000.json'
if not summary.exists():
    os.kill(pid,signal.SIGKILL)
    s.update(status='protocol_failure',error='Active arm failed during safe scope change')
    (r/'status.json').write_text(json.dumps(s,indent=2));raise RuntimeError('Active arm failed; do not continue')
os.kill(pid,signal.SIGKILL)
time.sleep(1)
(r/'controller.lock').unlink(missing_ok=True)
with (r/'logs/controller-after-scope-reduction.log').open('a') as log:
    p=subprocess.Popen(['/home/kaibo/miniconda3/envs/dcf-rag/bin/python','-u',str(r/'scripts/49_queue_unified_full.py')],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
(r/'logs/controller.pid').write_text(str(p.pid)+'\n')
