#!/usr/bin/env python3
"""Offline snapshot-paired SEF errors and MuSiQue hop-stratified metrics."""
import argparse
from pathlib import Path
from collections import defaultdict
from offline_analysis_common import DATASETS,read_results,gold,evidence,aggregate_evidence,final_keys,hop,mean,qa_metrics,write_outputs


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--baseline-dir',type=Path,required=True);p.add_argument('--sef-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    baseline,bc=read_results(a.baseline_dir);filtered,fc=read_results(a.sef_dir)
    if [r['query_id'] for r in baseline]!=[r['query_id'] for r in filtered] or bc['index_fingerprint']!=fc['index_fingerprint']:raise ValueError('Incompatible paired inputs/index')
    ids=[r['query_id'] for r in baseline];bq=qa_metrics(a.baseline_dir,ids);fq=qa_metrics(a.sef_dir,ids);gmap=gold(a.dataset);per=[];groups=defaultdict(list)
    for b,f in zip(baseline,filtered):
        qid=b['query_id'];g=gmap[qid];pre=b['merged_passage_keys'];post=final_keys(f)
        if not g:raise ValueError('Empty Gold')
        if pre!=f['merged_passage_keys']:raise ValueError('SEF prefilter candidates differ from baseline')
        if [k for k in pre if k in set(post)]!=post:raise ValueError('SEF changed order or added candidates')
        before=evidence(pre,g);after=evidence(post,g);removed=set(pre)-set(post)
        item={'query_id':qid,'hop':hop(qid) if a.dataset=='musique' else None,'before':before,'after':after,
              'candidate_missed_gold':len(g-set(pre)),'filter_removed_gold':len(removed&g),
              'filter_removed_nongold':len(removed-g),'final_nongold':len(set(post)-g),
              'pre_count':len(pre),'post_count':len(post),'removed_count':len(removed),
              'gold_retention':len(set(post)&g)/len(set(pre)&g) if set(pre)&g else None,
              'chain_broken':bool(before['fcr'] and not after['fcr']),
              'baseline_answer':bq[qid]['answer'],'sef_answer':fq[qid]['answer'],
              'f1_delta':fq[qid]['answer']['token_f1']-bq[qid]['answer']['token_f1'],
              'fallback':bool(f.get('sef_empty_context_fallback')),'scores':f['sef_scores']}
        per.append(item);groups['all'].append(item)
        if item['hop']:groups[f"{item['hop']}hop"].append(item)
    summaries={}
    for name,items in groups.items():
        hits=sum(x['before']['gold_hits'] for x in items);final=sum(x['post_count'] for x in items);gcount=sum(x['before']['gold_count'] for x in items)
        summaries[name]={'n':len(items),'pre_metrics':aggregate_evidence([x['before'] for x in items]),'post_metrics':aggregate_evidence([x['after'] for x in items]),
                         'baseline_em':mean([x['baseline_answer']['em'] for x in items]),'baseline_f1':mean([x['baseline_answer']['token_f1'] for x in items]),
                         'sef_em':mean([x['sef_answer']['em'] for x in items]),'sef_f1':mean([x['sef_answer']['token_f1'] for x in items]),
                         'mean_f1_delta':mean([x['f1_delta'] for x in items]),'mean_removed_context':mean([x['removed_count'] for x in items]),
                         'candidate_miss_passage_fraction':sum(x['candidate_missed_gold'] for x in items)/gcount,
                         'filter_false_negative_fraction':sum(x['filter_removed_gold'] for x in items)/hits if hits else None,
                         'final_non_gold_fraction':sum(x['final_nongold'] for x in items)/final if final else None,
                         'queries_with_gold_removed':sum(x['filter_removed_gold']>0 for x in items),'complete_chains_broken':sum(x['chain_broken'] for x in items),
                         'fallback_queries':sum(x['fallback'] for x in items)}
    summary={'dataset':a.dataset,'groups':summaries,'model_calls':0,'source_baseline':str(a.baseline_dir.resolve()),'source_sef':str(a.sef_dir.resolve()),
             'denominators':'candidate miss / all gold occurrences; filter FN / candidate-hit gold occurrences; final non-gold / final passage occurrences. Non-gold is a weak-label proxy, not semantic irrelevance.'}
    write_outputs(a.output,summary,per);print(a.output/'summary.json')
if __name__=='__main__':main()
