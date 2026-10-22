"""Report actual model-run task totals separately from copied/repaired records."""
import argparse,collections,hashlib,importlib.util,json
from repair_p0_inplace import A,ARMS,read,compatible,hid


def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',required=True,choices=['hotpotqa','two_wiki','musique']);args=p.parse_args();root=A/args.dataset
 spec=importlib.util.spec_from_file_location('p0_gate',str(__import__('repair_p0_inplace').ROOT/'src/hipporag/egr_gate.py'));gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
 inp=read(root/'p0-repair-input.json')['rows'];total=collections.Counter();report={}
 snapshots=list((root/'p0-snapshots').glob('*.json'));assert len(snapshots)==1000,'final workload requires complete canonical snapshots'
 for arm in ARMS:
  count=collections.Counter()
  for r in inp:
   name=hashlib.sha256(r['id'].encode()).hexdigest()+'.json';path=root/'runs'/arm/'items'/name;x=read(path)
   original=A/'p0-original-backup'/path.relative_to(A);old=read(original) if original.exists() else x
   s=read(root/'p0-snapshots'/name);dense=arm in ['dense','dense-egr'];docs=s['dense_docs'] if dense else s['native20'][:5]
   answer=s['dense' if dense else 'native']['answer'];ids=list(map(hid,docs));bad=not compatible(old,ids,r['plans'],answer,arm)
   fixed=x.get('p0_repair',{}).get('version')=='p0-inplace-v1';count['records_to_repair']+=bad;count['records_repaired']+=fixed
   if bad:
    need=arm not in ['native5','dense'] and (arm=='full-chain' or gate.decide(r['question'],answer,docs).route_to_repair)
    if need and arm=='egr':
     pair=root/'frozen-egr/items'/name
     pair_original=A/'p0-original-backup'/pair.relative_to(A)
     if pair.exists() and compatible(read(pair_original if pair_original.exists() else pair),ids,r['plans'],answer,arm):need=False
    count['chain_tasks_required']+=need;count['chain_tasks_saved']+=fixed and need
  report[arm]=dict(count);total.update(count)
 initial=sum((not read(p)['native']['reused'])+(not read(p)['dense']['reused']) for p in snapshots)
 print(json.dumps({'dataset':args.dataset,'unit':'one query-condition runtime task, not API calls','arms':report,'totals':dict(total),
  'initial_qa_tasks':initial,'all_model_tasks_required':total['chain_tasks_required']+initial,
  'all_model_tasks_saved':total['chain_tasks_saved']+initial},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
