#!/usr/bin/env python3
"""Direct full Random-SEF 5+5, then guarded replacement of the pending paper row."""
import json,os,subprocess,sys,hashlib
from pathlib import Path
from datetime import datetime,timezone
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
PENDING='DCD & Random-SEF（5+5保护） & -- & -- & -- & -- & -- & --'
def load(p):return json.loads(p.read_text())
def atomic(p,d):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 owner=ROOT/'experiment/experiment_results/sef-random-protected-full-01'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Owned copy only')
 fd=os.open(owner/'controller.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
 state={'status':'running','pid':os.getpid(),'completed':[],'started_at':datetime.now(timezone.utc).isoformat()};atomic(owner/'status.json',state)
 try:
  summaries=[]
  for ds in ('hotpotqa','two_wiki','musique'):
   state['current']=ds+'/dcd-random-sef';atomic(owner/'status.json',state)
   folder=owner/ds/'dcd-random-sef';target=folder/'summary-1000.json'
   if not target.exists():
    with (owner/'logs'/f'{ds}.log').open('a') as log:
     p=subprocess.run([sys.executable,'-u',str(owner/'scripts/17_run_random_protected_arm.py'),'--dataset',ds,'--arm','dcd-random-sef','--workers','5','--execute'],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=log,stderr=subprocess.STDOUT)
    if p.returncode:raise RuntimeError('Arm failed; successful items preserved')
   s=load(target);c=load(folder/'contract.json');rows=[load(p) for p in (folder/'items').glob('*.json')]
   fp=hashlib.sha256(json.dumps(c,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
   if s['n']!=1000 or len(rows)!=1000 or len({r['query_id'] for r in rows})!=1000:raise ValueError('Count mismatch')
   if any(r['status']!='success' or r['fingerprint']!=fp or not set(r['protected_keys'])<=set(r['keys']) for r in rows):raise ValueError('Output invariant failed')
   for p in list((folder/'requests').glob('*.json'))+list((folder/'recovery-requests').glob('*.json')):
    d=load(p)
    if d.get('status')!='responded' or d.get('http_status')!=200:raise ValueError('Request ledger incomplete')
   summaries.append(s);state['completed'].append(ds+'/dcd-random-sef');atomic(owner/'status.json',state)
  metrics=['/'.join(f'{100*v:.1f}' for v in (s['em'],s['f1'],s['evidence']['evidence_recall'],s['evidence']['fcr'])) for s in summaries]
  row='DCD & Random-SEF（5+5保护） & '+' & '.join(metrics)+' & '+'/'.join(f'{s["avg_context"]:.1f}' for s in summaries)+' & '+'/'.join(f'{s["qa_prompt_tokens_per_item_mean"]:.1f}' for s in summaries)+' & 1000'
  atomic(owner/'full-summary.json',{'n':3000,'datasets':summaries,'paper_row':row})
  paper=ROOT.parent/'manuscript-zh.tex';text=paper.read_text()
  if text.count(PENDING)!=1:
   state.update(status='qa_complete_paper_row_changed_awaiting_manual_fill',paper_row=row);atomic(owner/'status.json',state);return
  # Replace only the unchanged placeholder; keep concurrent author edits elsewhere.
  (owner/'manuscript-before-random-row.tex').write_text(text)
  paper.write_text(text.replace(PENDING,row,1))
  state.update(status='all_complete_audited_paper_row_filled',finished_at=datetime.now(timezone.utc).isoformat());atomic(owner/'status.json',state)
 except Exception as e:
  state.update(status='protocol_failure',error=repr(e));atomic(owner/'status.json',state);raise
 finally:(owner/'controller.lock').unlink(missing_ok=True)
if __name__=='__main__':main()
