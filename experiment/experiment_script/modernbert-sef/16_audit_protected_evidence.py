#!/usr/bin/env python3
"""Offline evidence removal/addition audit; frozen outputs only, no model calls."""
import json,hashlib
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def load(p):return json.loads(p.read_text())
def main():
 owner=ROOT/'experiment/experiment_results/sef-protected-comparison-full-01'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Owned copy only')
 output={}
 for ds in ('hotpotqa','two_wiki','musique'):
  gold={}
  for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines():
   r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
  ids=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines() if l.strip()]
  assert len(ids)==1000 and len(set(ids))==1000
  output[ds]={}
  for arm in ('native-dense-sef','dcd-dense-sef'):
   per=[]
   for q in ids:
    new=load(owner/ds/arm/'items'/f'{q}.json')
    oldroot=(ROOT/'experiment/experiment_results/sef-test-sensitivity-01'/ds/'dense/tau-0.009000') if arm=='native-dense-sef' else (ROOT/'experiment/experiment_results/sef-followup-full-01'/ds/'dcd-dense-sef')
    old=load(oldroot/'items'/f'{q}.json');pool=set(new['pool']);selected=set(new['keys']);prior=set(old['keys']);g=gold[q];protected=set(new['protected_keys'])
    assert new['status']=='success' and old['status']=='success' and new['query_id']==q and protected<=selected<=pool
    if arm=='dcd-dense-sef':assert new['pool']==old['pool']
    else:
     scores=load(ROOT/'experiment/experiment_results/sef-test-sensitivity-01'/ds/'dense/scores'/f'{q}.json');assert new['pool']==[s['key'] for s in scores['scores']]
    assert prior<=selected # protection at fixed tau can only add, never remove, old selected passages
    prefix=set(new['pool'][:len(new['keys'])]);hit=pool&g;removed=hit-selected;old_removed=hit-prior
    per.append({'id':q,'pool_count':len(pool),'selected_count':len(selected),'old_selected_count':len(prior),
     'hit_gold':len(hit),'protected_gold':len(protected&g),'removed_gold':len(removed),'old_removed_gold':len(old_removed),
     'removed_non_gold':len((pool-selected)-g),'chain_before':int(g<=pool),'chain_after':int(g<=selected),'old_chain_after':int(g<=prior),
     'chain_broken':int(g<=pool and not g<=selected),'old_chain_broken':int(g<=pool and not g<=prior),
     'restored_gold':len((selected-prior)&g),'extra_non_gold':len((selected-prior)-g),
     'er':len(selected&g)/len(g),'old_er':len(prior&g)/len(g),
     'tail_added_gold':len((selected-prefix)&g),'prefix_removed_gold':len((prefix-selected)&g),
     'tail_selected':len(selected-prefix),'prefix_er':len(prefix&g)/len(g),'prefix_fcr':int(g<=prefix)})
   sums={k:sum(r[k] for r in per) for k in per[0] if k!='id'}
   sums['gold_deletion_rate']=sums['removed_gold']/sums['hit_gold'];sums['old_gold_deletion_rate']=sums['old_removed_gold']/sums['hit_gold']
   sums['queries_with_gold_removal']=sum(r['removed_gold']>0 for r in per);sums['queries_with_restored_gold']=sum(r['restored_gold']>0 for r in per)
   sums['chains_restored']=sum(r['chain_after'] and not r['old_chain_after'] for r in per)
   output[ds][arm]={'n':1000,'totals':sums,'per_item':per}
 dest=owner/'evidence-audit.json'
 if dest.exists():raise FileExistsError('Preserve prior audit')
 dest.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
 for ds,arms in output.items():
  for arm,r in arms.items():print(ds,arm,json.dumps(r['totals'],ensure_ascii=False))
if __name__=='__main__':main()
