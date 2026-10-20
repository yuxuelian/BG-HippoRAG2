"""Audit completed controls against frozen Native100; no model requests.
Partial or incompatible arms are reported, never silently declared reusable.
"""
import argparse,hashlib,json
from pathlib import Path
from common import OUTPUT,atomic
from same_evidence import baseline_records,digest,item_path,read

def inspect(dataset,run_id,arm,baseline,runtime):
 result={'dataset':dataset,'run_id':run_id,'arm':arm,'reusable':False,'reasons':[]}
 root=OUTPUT/run_id/dataset/arm/'smoke-100';mp=root/'run-manifest.json'
 if not mp.is_file():result['reasons'].append('missing_manifest');return result
 x=read(mp);base,records=baseline_records(baseline,runtime)
 for key in ['dataset','runtime_sha256','index_manifest_sha256','model_identity','endpoint','prompt_hash','comparability_key']:
  if x.get(key)!=base.get(key):result['reasons'].append('mismatch:'+key)
 if x.get('status')!='complete' or x.get('completed')!=100 or x.get('failed_ids'):result['reasons'].append('incomplete')
 if x.get('ordered_ids')!=base.get('ordered_ids'):result['reasons'].append('ordered_ids')
 if x.get('arm')!=arm:result['reasons'].append('arm')
 expected={'dense_enabled':False,'egr_enabled':True}
 if x.get('switches')!=expected:result['reasons'].append('switches')
 for kind in ['qa_usage','retrieval_usage']:
  u=x.get(kind,{})
  if u.get('errors')!=0 or not all(isinstance(u.get(k),int) and u[k]>=0 for k in ['attempted','completed','prompt_tokens','completion_tokens']):result['reasons'].append('usage:'+kind)
  elif u['attempted']!=u['completed']:result['reasons'].append('partial_calls:'+kind)
 for row,_,_ in records:
  p=item_path(root,row['id'])
  if not p.is_file():result['reasons'].append('missing_item:'+row['id']);continue
  z=read(p)
  if z.get('id')!=row['id'] or z.get('question')!=row['question'] or z.get('arm')!=arm:result['reasons'].append('identity:'+row['id'])
 expected={item_path(root,r['id']).name for r,_,_ in records}
 if {p.name for p in (root/'items').glob('*.json')}!=expected:result['reasons'].append('item_set')
 # Baseline EGR subquery map must be exactly the same bytes; control knobs checked separately.
 if digest(x['subqueries'])!=digest(base['subqueries']):result['reasons'].append('subquery_hash')
 knobs=(x.get('bridge_top_k',3),x.get('budget_offset',2))
 expected_knobs={'sens-k1-v1':(1,2),'sens-k5-v1':(5,2),'sens-b1-v1':(3,1),'sens-b3-v1':(3,3),'ctl-v1':(3,2)}[run_id]
 if knobs!=expected_knobs:result['reasons'].append('variant_knobs')
 result.update(reusable=not result['reasons'],manifest_sha256=digest(mp),baseline_manifest_sha256=digest(Path(baseline)/'run-manifest.json'),items=100,variant_knobs=knobs)
 return result

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);a=p.parse_args();out=[]
 for d in ['hotpotqa','two_wiki','musique']:
  base=OUTPUT/'smoke100-v4-20261019'/d/'native5/smoke-100';runtime=OUTPUT/'prepared/smoke100-20261019'/d/'runtime.jsonl'
  for run,arm in [('ctl-v1','full-chain'),('ctl-v1','egr-no-retrieval')]+[(f'sens-{x}-v1','egr') for x in ['k1','k5','b1','b3']]:out.append(inspect(d,run,arm,base,runtime))
 a.output.resolve().relative_to(OUTPUT.resolve());
 if a.output.exists():raise ValueError('output exists')
 atomic(a.output,{'results':out,'summary':{'total':len(out),'reusable':sum(x['reusable'] for x in out)},'audit_scope':'recorded contracts; source prompt and evaluator semantic identity require independent confirmation'})
 print(json.dumps({'total':len(out),'reusable':sum(x['reusable'] for x in out),'not_reusable':[x for x in out if not x['reusable']]},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
