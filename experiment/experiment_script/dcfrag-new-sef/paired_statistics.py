#!/usr/bin/env python3
"""Offline paired answer/evidence stats and bootstrap CIs, with explicit families."""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.stats import binomtest,wilcoxon
from offline_analysis_common import DATASETS,read_results,qa_metrics,gold,final_keys,evidence,mean,write_outputs


def holm(pvalues):
    order=sorted(range(len(pvalues)),key=lambda i:pvalues[i]);adjusted=[0.]*len(pvalues);last=0.
    for rank,i in enumerate(order):
        last=max(last,min(1.,(len(pvalues)-rank)*pvalues[i]));adjusted[i]=last
    return adjusted


def bootstrap_delta(delta,seed,repeats):
    rng=np.random.default_rng(seed);n=len(delta);values=[]
    # Bounded memory even for long datasets/large bootstrap counts.
    for start in range(0,repeats,256):
        size=min(256,repeats-start);indices=rng.integers(0,n,size=(size,n));values.extend(delta[indices].mean(axis=1))
    return [float(x) for x in np.quantile(values,[.025,.975])]


def binary_test(before,after):
    before=np.asarray(before,dtype=int);after=np.asarray(after,dtype=int)
    lost=int(((before==1)&(after==0)).sum());gained=int(((before==0)&(after==1)).sum())
    return {'lost':lost,'gained':gained,'p':float(binomtest(gained,lost+gained,.5).pvalue) if lost+gained else 1.,'method':'exact two-sided McNemar/binomial discordant pairs'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--stage',default='full',choices=('smoke-100','full'));p.add_argument('--output',type=Path,required=True);p.add_argument('--bootstrap',type=int,default=10000);p.add_argument('--seed',type=int,default=42);a=p.parse_args()
    if a.bootstrap<100:raise ValueError('Use >=100 bootstrap repetitions')
    comparisons=[('native20','dcd-all'),('native20','native20-sef'),('dcd-all','dcd-sef'),('native20','dcd-sef')]
    results=[];per=[]
    for ds in DATASETS:
        gmap=gold(ds);runs={};qa={};contracts={}
        for arm in ('native20','native20-sef','dcd-all','dcd-sef'):
            runs[arm],contracts[arm]=read_results(a.root/a.stage/arm/ds);qa[arm]=qa_metrics(a.root/a.stage/arm/ds,[r['query_id'] for r in runs[arm]])
        for base,arm in comparisons:
            before=runs[base];after=runs[arm];ids=[r['query_id'] for r in before]
            if ids!=[r['query_id'] for r in after] or contracts[base]['index_fingerprint']!=contracts[arm]['index_fingerprint']:raise ValueError('Paired dataset/index mismatch')
            if arm.endswith('sef') and ((base=='native20' and arm=='native20-sef') or (base=='dcd-all' and arm=='dcd-sef')):
                if any(b['merged_passage_keys']!=f['merged_passage_keys'] for b,f in zip(before,after)):raise ValueError('SEF effect comparison requires equal snapshots')
            bv=np.array([qa[base][q]['answer']['token_f1'] for q in ids]);av=np.array([qa[arm][q]['answer']['token_f1'] for q in ids]);delta=av-bv
            em_before=[qa[base][q]['answer']['em'] for q in ids];em_after=[qa[arm][q]['answer']['em'] for q in ids]
            fcr_before=[evidence(final_keys(r),gmap[r['query_id']])['fcr'] for r in before];fcr_after=[evidence(final_keys(r),gmap[r['query_id']])['fcr'] for r in after]
            if any(x is None for x in fcr_before+fcr_after):raise ValueError('Missing Gold FCR')
            emtest=binary_test(em_before,em_after);fcrtest=binary_test(fcr_before,fcr_after)
            # Fixed method and explicit zero/tie handling. Do not interpret p>0.05 as noninferiority.
            wp=float(wilcoxon(delta,zero_method='wilcox',alternative='two-sided',method='approx').pvalue) if np.any(delta) else 1.
            row={'dataset':ds,'comparison':f'{arm} minus {base}','n':len(ids),'em_delta':mean(em_after)-mean(em_before),
                 'f1_delta':float(delta.mean()),'f1_bootstrap_95ci':bootstrap_delta(delta,a.seed,a.bootstrap),
                 'fcr_delta':mean(fcr_after)-mean(fcr_before),'em_test':emtest,'f1_test':{'p':wp,'method':'Wilcoxon two-sided, zero_method=wilcox, normal approximation'},'fcr_test':fcrtest}
            results.append(row)
            per.extend({'dataset':ds,'comparison':row['comparison'],'query_id':q,'f1_delta':float(d),'em_delta':float(ea-eb),'fcr_delta':fa-fb} for q,d,ea,eb,fa,fb in zip(ids,delta,em_after,em_before,fcr_after,fcr_before))
    for base,arm in comparisons:
        group=[r for r in results if r['comparison']==f'{arm} minus {base}']
        for metric in ('em_test','f1_test','fcr_test'):
            adjusted=holm([r[metric]['p'] for r in group])
            for r,pv in zip(group,adjusted):r[metric]['holm_p']=pv
    summary={'results':results,'bootstrap_repetitions':a.bootstrap,'seed':a.seed,'families':'For each comparison and each metric, Holm over three datasets; not across all 12 comparisons. No mixed-metric p-value family.',
             'interpretation':'Descriptive paired tests; absent an independently predeclared noninferiority margin, nonsignificance is NOT evidence of quality retention. F1 is answer token-F1, not classifier F1. No new model calls.'}
    write_outputs(a.output,summary,per);print(a.output/'summary.json')
if __name__=='__main__':main()
