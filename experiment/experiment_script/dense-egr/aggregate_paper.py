"""Aggregate scored Smoke-100 items into the numbers used by the manuscript.
Inputs are offline scoring outputs only; no model calls.
"""
import argparse,json,random,statistics
from pathlib import Path
from common import OUTPUT,atomic

def load_items(root):
 rows=[]
 for f in sorted((root).glob('*.jsonl')):
  rows.extend(json.loads(l) for l in f.read_text().splitlines() if l.strip())
 return rows
def mean(xs):return statistics.mean(xs) if xs else None
def summarize(rows):
 assert rows
 return {'n':len(rows),'em':mean([r['em'] for r in rows]),'f1':mean([r['token_f1'] for r in rows]),'initial_recall':mean([r['initial_recall'] for r in rows]),'final_recall':mean([r['final_recall'] for r in rows]),'initial_fcr':mean([float(r['initial_complete']) for r in rows]),'final_fcr':mean([float(r['final_complete']) for r in rows]),'routed':mean([float(r['routed']) for r in rows]),'p95_seconds':sorted(r['elapsed_seconds'] for r in rows)[min(len(rows)-1,int(.95*len(rows)))]}
def paired(a,b):
 ids=sorted(set(a)&set(b));assert len(ids)>1
 d=[b[i]['em']-a[i]['em'] for i in ids];r=random.Random(42);n=len(d)
 draws=sorted(sum(d[r.randrange(n)] for _ in range(n))/n for _ in range(10000))
 return {'n':n,'delta_em':mean(d),'wins':sum(x>0 for x in d),'ties':sum(x==0 for x in d),'losses':sum(x<0 for x in d),'ci95':[draws[249],draws[9749]]}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--scored',type=Path,required=True);ap.add_argument('--name',required=True);ap.add_argument('--run-ids',nargs='+',required=True);a=ap.parse_args()
 table={}
 for run_id in a.run_ids:
  for path in sorted((a.scored/run_id).glob('*/*/items.jsonl')):
   dataset,condition=path.parts[-3],path.parts[-2]
   rows=load_items(path.parent)
   table[f'{dataset}/{condition}']=summarize(rows)
   if condition!='native5':
    native=a.scored/run_id/dataset/'native5'/'items.jsonl'
    if native.is_file():
     table[f'{dataset}/{condition}']['vs_native5']=paired({r['id']:r for r in map(json.loads,native.read_text().splitlines())},{r['id']:r for r in rows})
 out=OUTPUT/'paper'/a.name/'aggregate.json';out.parent.mkdir(parents=True,exist_ok=True);assert not out.exists();atomic(out,table)
 for k,v in sorted(table.items()):print(k,json.dumps(v,ensure_ascii=False))
if __name__=='__main__':main()
