"""Offline scoring and paired analysis for a completed frozen-evidence experiment."""
import argparse,json,statistics,random
from pathlib import Path
from common import OUTPUT,atomic
from same_evidence import read,baseline_records,digest,item_path
from score_smoke import em,f1,md5

def main():
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--snapshot',required=True,type=Path);p.add_argument('--runtime',required=True,type=Path);p.add_argument('--gold',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
 run=read(a.run/'manifest.json');snap=read(a.snapshot/'snapshot-manifest.json')
 if run.get('status')!='complete' or run.get('stage') not in ('smoke-100','full') or run.get('completed')!=snap['count']:raise ValueError('complete matching-count run required')
 if run['snapshot_sha256']!=digest(a.snapshot/'items.jsonl') or run['snapshot_sha256']!=snap['snapshot_sha256']:raise ValueError('snapshot mismatch')
 _,base=baseline_records(snap['baseline_root'],a.runtime);gold={g['id']:g for g in map(json.loads,a.gold.read_text().splitlines())};rs=[]
 for row,b,p in base:
  x=read(item_path(a.run,row['id']));g=gold[row['id']]
  evidence={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']}
  if not evidence or x['initial_context_ids']!=b['initial_context_ids'] or x['baseline_answer']!=b['answer']:raise ValueError('evidence or baseline mismatch')
  rs.append({'id':row['id'],'initial_complete':evidence<=set(x['initial_context_ids']),'baseline_em':em(b['answer'],g['answers']),'egr_em':em(x['answer'],g['answers']),'baseline_f1':f1(b['answer'],g['answers']),'egr_f1':f1(x['answer'],g['answers']),'routed':x['routed']})
 def summary(a):
  if not a:return {'n':0}
  ds=[r['egr_em']-r['baseline_em'] for r in a];n=len(a);rng=random.Random(42)
  draws=sorted(sum(ds[rng.randrange(n)] for _ in range(n))/n for _ in range(10000))
  return {'n':n,'baseline_em':statistics.mean(r['baseline_em'] for r in a),'egr_em':statistics.mean(r['egr_em'] for r in a),'baseline_f1':statistics.mean(r['baseline_f1'] for r in a),'egr_f1':statistics.mean(r['egr_f1'] for r in a),'wins':sum(d>0 for d in ds),'ties':sum(d==0 for d in ds),'losses':sum(d<0 for d in ds),'routed':sum(r['routed'] for r in a),'delta_em_ci95':[draws[249],draws[9749]]}
 out={'schema':'same-evidence-scores-v1','dataset':snap['dataset'],'all':summary(rs),'initial_complete':summary([r for r in rs if r['initial_complete']]),'initial_incomplete':summary([r for r in rs if not r['initial_complete']]),'qa_incremental_usage':run['qa_usage'],'retrieval_incremental_usage':run['retrieval_usage'],'gold_scope':'offline only','baseline_reuse':'native answer and top5 from audited baseline'}
 path=a.output;path.resolve().relative_to(OUTPUT.resolve());
 if path.exists():raise ValueError('output already exists')
 atomic(path,out);print(json.dumps(out,indent=2))
if __name__=='__main__':main()
