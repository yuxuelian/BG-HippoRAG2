#!/usr/bin/env python3
"""Offline Native20 Dense-SEF vs Native prefix with per-query equal count.
No API/model calls. Gold is used only for completed-output diagnostics.
"""
import json,hashlib
from pathlib import Path
import numpy as np
from scipy.stats import wilcoxon,binomtest
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def holm(values):
 order=np.argsort(values);out=[0.]*len(values);prev=0.
 for j,i in enumerate(order):prev=max(prev,min(1.,(len(values)-j)*values[i]));out[i]=prev
 return out
def main():
 owner=ROOT/'experiment/experiment_results/native-sef-matched-stats-01'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Execute owning copy only')
 dest=owner/'statistics.json'
 if dest.exists():raise FileExistsError('Preserve prior statistics')
 report={'comparison':'Native20 Dense-SEF tau.009 minus Native Top-xN, xN=SEF selected count',
  'bootstrap':{'samples':10000,'seed':42,'unit':'query','ci':'percentile 95%'},
  'tests':'two-sided Wilcoxon F1; exact McNemar EM/FCR; Holm across 3 datasets per metric',
  'interpretation':'tail starts at one-based rank xN+1; observational subset breakdown is not causal attribution', 'datasets':{}}
 for ds in ('hotpotqa','two_wiki','musique'):
  aroot=ROOT/'experiment/experiment_results/sef-test-sensitivity-01'/ds/'dense'
  broot=ROOT/'experiment/experiment_results/sef-followup-full-01'/ds/'native-at-xN'
  ac=load(aroot/'contract.json');bc=load(broot/'contract.json')
  ag={k:v for k,v in ac['generation'].items() if k!='endpoint'}
  if ag!=bc['generation'] or ac['index_fingerprint']!=bc['index_fingerprint']:raise ValueError('Comparability mismatch')
  summary=next(c for c in load(aroot/'summary-1000.json')['conditions'] if c['tau']==.009)
  sa={r['id']:r for r in summary['per_item']};sb={r['id']:r for r in load(broot/'summary-1000.json')['per_item']}
  if set(sa)!=set(sb) or len(sa)!=1000:raise ValueError('Paired IDs mismatch')
  gold={}
  for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines():
   r=json.loads(l);block=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in block['evidence']}
  per=[]
  for q in sorted(sa):
   a=load(aroot/'tau-0.009000/items'/f'{q}.json');b=load(broot/'items'/f'{q}.json');scores=load(aroot/'scores'/f'{q}.json');pool=[s['key'] for s in scores['scores']];x=len(a['keys'])
   if a['status']!='success' or b['status']!='success' or a['query_id']!=q or b['query_id']!=q:raise ValueError('Invalid item')
   if a['fingerprint']!=digest(ac) or b['fingerprint']!=digest(bc) or scores['fingerprint']!=digest(ac):raise ValueError('Fingerprint mismatch')
   if len(b['keys'])!=x or b['keys']!=pool[:x] or b['pool']!=pool:raise ValueError('Not strict same-pool equal count')
   if [k for k in pool if k in set(a['keys'])]!=a['keys']:raise ValueError('Order/selection mismatch')
   g=gold[q];aa=set(a['keys']);bb=set(b['keys']);tail=aa-set(pool[:x]);dropped=bb-aa
   per.append({'id':q,'x':x,'selected_tail_ranks':[j+1 for j,k in enumerate(pool) if k in tail],
    'tail_selected':len(tail),'tail_gold':len(tail&g),'prefix_gold_removed':len(dropped&g),
    'em_a':sa[q]['em'],'em_b':sb[q]['em'],'f1_a':sa[q]['f1'],'f1_b':sb[q]['f1'],
    'er_a':len(aa&g)/len(g),'er_b':len(bb&g)/len(g),'fcr_a':int(g<=aa),'fcr_b':int(g<=bb)})
  stats={}
  for metric in ('em','f1','er','fcr'):
   a=np.array([r[metric+'_a'] for r in per]);b=np.array([r[metric+'_b'] for r in per]);d=a-b
   rng=np.random.default_rng(42);means=np.concatenate([d[rng.integers(0,1000,(100,1000))].mean(axis=1) for _ in range(100)])
   if metric in ('em','fcr'):
    lose=int(((a==0)&(b==1)).sum());win=int(((a==1)&(b==0)).sum());p=float(binomtest(lose,lose+win,.5).pvalue) if lose+win else 1.
   else:p=float(wilcoxon(d,alternative='two-sided',zero_method='wilcox',method='auto').pvalue) if np.any(d) else 1.
   stats[metric]={'a':float(a.mean()),'b':float(b.mean()),'delta_pp':100*float(d.mean()),'ci95_pp':(100*np.quantile(means,[.025,.975])).tolist(),'p':p,
    'improved':int((d>0).sum()),'regressed':int((d<0).sum()),'tied':int((d==0).sum())}
  changed=[r for r in per if r['tail_selected']];unchanged=[r for r in per if not r['tail_selected']]
  def subset(rows):
   return {'n':len(rows),'delta_f1_pp':100*sum(r['f1_a']-r['f1_b'] for r in rows)/len(rows) if rows else None,
    'improved':sum(r['f1_a']>r['f1_b'] for r in rows),'regressed':sum(r['f1_a']<r['f1_b'] for r in rows)}
  report['datasets'][ds]={'n':1000,'source_sef':str(aroot/'tau-0.009000'),'source_prefix':str(broot),'statistics':stats,
   'tail':{'queries_with_tail_selection':len(changed),'selected_tail_passages':sum(r['tail_selected'] for r in per),'selected_tail_gold':sum(r['tail_gold'] for r in per),
    'removed_prefix_gold':sum(r['prefix_gold_removed'] for r in per),'tail_selection_subset':subset(changed),'same_context_subset':subset(unchanged)},'per_item':per}
 for metric in ('em','f1','er','fcr'):
  ds=list(report['datasets']);vals=[report['datasets'][d]['statistics'][metric]['p'] for d in ds]
  for d,p in zip(ds,holm(vals)):report['datasets'][d]['statistics'][metric]['p_holm']=p
 dest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 for ds,r in report['datasets'].items():print(ds,json.dumps({k:v for k,v in r.items() if k!='per_item'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
