"""Reconcile revised MuSiQue source metrics with transactional revision backups."""
import os,json
from pathlib import Path
import finalize_p0_inplace as f
from adopt_one_complete_snapshot import W
from repair_p0_inplace import A,read,sha
B=W/'derived-original-backup'
def atomic(p,x):
 p=Path(p);assert p.is_relative_to(A)
 if p.exists():
  b=B/p.relative_to(A)
  if not b.exists():b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(p.read_bytes())
 if not os.access(p.parent,os.W_OK):p.parent.chmod(0o755)
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.revision-tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2));os.replace(tmp,p)
def main():
 assert read(W/'adoption-audit.json')['status']=='applied'
 f.atomic=atomic
 # Preserve all legacy JSONL summaries before the existing offline reconciliation writes them.
 for p in (A/'musique').glob('scored-*/items.jsonl'):
  b=B/p.relative_to(A)
  if not b.exists():b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(p.read_bytes())
 f.run('musique')
 # Verifier behavior is from canonical EGR trace, not stale frozen-copy internal events.
 from score_generic import em
 gold={x['id']:x for x in map(json.loads,(A/'musique/gold-evaluation-only.jsonl').read_text().splitlines())};counts=[0,0,0]
 for p in (A/'musique/runs/egr/items').glob('*.json'):
  x=read(p)
  for e in (x.get('trace') or {}).get('events',[]):
   if e.get('kind')=='answer_consistency_check':
    b,a=e['before'],e['after'];counts[0]+=b!=a;counts[1]+=not em(b,gold[x['id']]['answers']) and em(a,gold[x['id']]['answers']);counts[2]+=em(b,gold[x['id']]['answers']) and not em(a,gold[x['id']]['answers'])
 tables=read(A/'tables.json');tables['musique']['paired']['gate']['verifier']=counts;atomic(A/'tables.json',tables)
 print('Recomputed MuSiQue source metrics and paired CIs; verifier',counts)
if __name__=='__main__':main()
