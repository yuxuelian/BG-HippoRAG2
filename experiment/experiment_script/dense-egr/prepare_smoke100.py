"""Create a Gold-blind fixed smoke-100 runtime projection and EGR subquery map.
It copies only id/question/subqueries from a prior question-only decomposition
artifact; it never writes answers or official evidence to the runtime files.
"""
import argparse,json,hashlib
from pathlib import Path
from common import OUTPUT,atomic

def main():
 p=argparse.ArgumentParser();p.add_argument('--runtime',type=Path,required=True);p.add_argument('--decomposed-items',type=Path,required=True);p.add_argument('--dataset',required=True);p.add_argument('--name',default='smoke-100');a=p.parse_args()
 rows=[json.loads(x) for x in a.runtime.read_text().splitlines() if x.strip()][:100]
 assert len(rows)==100 and all(set(x)>= {'id','question'} for x in rows)
 records={}
 for path in a.decomposed_items.glob('*.json'):
  x=json.loads(path.read_text());assert x['dataset']==a.dataset
  records[x['id']]=x
 assert all(x['id'] in records for x in rows),'missing precomputed decomposition'
 sub={}
 for row in rows:
  x=records[row['id']];assert x['question']==row['question']
  plan=x['decomposed_questions'];assert isinstance(plan,list) and 1<=len(plan)<=4 and all(isinstance(q,str) and q.strip() for q in plan)
  sub[row['question']]=plan
 assert len(sub)==100
 out=OUTPUT/'prepared'/a.name/a.dataset;assert not out.exists();out.mkdir(parents=True)
 runtime=out/'runtime.jsonl';runtime.write_text(''.join(json.dumps({'id':x['id'],'question':x['question']},ensure_ascii=False)+'\n' for x in rows))
 atomic(out/'subqueries.json',sub)
 atomic(out/'projection-manifest.json',{'dataset':a.dataset,'n':100,'ordered_id_sha256':hashlib.sha256(json.dumps([x['id'] for x in rows]).encode()).hexdigest(),'runtime_fields':['id','question'],'subquery_fields':['question','subqueries'],'gold_exposed_to_models':False,'source':'precomputed question-only decomposition artifact'})
 print(out)
if __name__=='__main__':main()
