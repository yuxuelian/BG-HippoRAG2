#!/usr/bin/env python3
"""Offline paired statistics and input-size metrics; no model calls or paper writes."""
import json
from pathlib import Path
import numpy as np
from scipy.stats import wilcoxon,binomtest
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def load(p):return json.loads(p.read_text())
def holm(values):
 order=np.argsort(values);out=[0.]*len(values);previous=0.
 for j,i in enumerate(order):previous=max(previous,min(1.,(len(values)-j)*values[i]));out[i]=previous
 return out
def main():
 owner=ROOT/'experiment/experiment_results/unified-qa-full-01'
 if Path(__file__).resolve().parent!=owner/'scripts':raise ValueError('Owner only')
 report={'protocol':'new QA responses only; bootstrap 10000/seed42; two-sided Wilcoxon and exact McNemar; Holm across datasets per metric','datasets':{}}
 for ds in ('hotpotqa','two_wiki','musique'):
  top=load(owner/ds/'native-top5/summary-1000.json')
  newroot=ROOT/'experiment/experiment_results/sef-followup-full-01'/ds/'dcd-dense-sef'
  new=load(newroot/'summary-1000.json');a={r['id']:r for r in new['per_item']};b={r['id']:r for r in top['per_item']}
  if set(a)!=set(b) or len(a)!=1000:raise ValueError('Paired IDs mismatch')
  ids=sorted(a);res={}
  for metric in ('em','f1','fcr'):
   x=np.array([a[i][metric] for i in ids]);y=np.array([b[i][metric] for i in ids]);diff=x-y
   if metric=='f1':
    rng=np.random.default_rng(42);means=[]
    for _ in range(100):means.extend(diff[rng.integers(0,len(ids),size=(100,len(ids)))].mean(axis=1).tolist())
    ci=np.quantile(means,[.025,.975]).tolist();p=float(wilcoxon(diff,zero_method='wilcox',alternative='two-sided',method='auto').pvalue) if np.any(diff) else 1.
   else:
    n01=int(((x==0)&(y==1)).sum());n10=int(((x==1)&(y==0)).sum());p=float(binomtest(n01,n01+n10,.5).pvalue) if n01+n10 else 1.;ci=None
   res[metric]={'delta':float(diff.mean()),'p':p,'ci95':ci}
  pre=load(owner/ds/'dcd-all/summary-1000.json')
  rows=[load(p) for p in (newroot/'items').glob('*.json')]
  if len(rows)!=1000:raise ValueError('Incomplete new SEF rows')
  post_prompt=sum((r.get('format_recovery') or r['raw_response'])['usage']['prompt_tokens'] for r in rows)/1000
  report['datasets'][ds]={'paired_dcf_vs_native5':res,'dcd_compression':{'pre_k':pre['avg_context'],'post_k':new['avg_context'],
    'context_reduction':1-new['avg_context']/pre['avg_context'],'pre_prompt':pre['qa_prompt_tokens_per_item_mean'],'post_prompt':post_prompt,
    'prompt_reduction':1-post_prompt/pre['qa_prompt_tokens_per_item_mean']},'native5_summary':str(owner/ds/'native-top5/summary-1000.json'),'dcf_summary':str(newroot/'summary-1000.json')}
 for metric in ('em','f1','fcr'):
  ds=list(report['datasets']);pvals=[report['datasets'][d]['paired_dcf_vs_native5'][metric]['p'] for d in ds]
  for d,p in zip(ds,holm(pvals)):report['datasets'][d]['paired_dcf_vs_native5'][metric]['p_holm']=p
 (owner/'unified-offline-metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
