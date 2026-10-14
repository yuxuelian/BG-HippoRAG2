#!/usr/bin/env python3
"""Offline fair paired stats for equal per-query context-count comparisons."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from scipy.stats import wilcoxon
from budget_control_runtime import ROOT
sys.path.insert(0,str(ROOT/'experiment/experiment_script/dcfrag-new-sef'))
from offline_analysis_common import read_results,qa_metrics,gold,evidence
from paired_statistics import bootstrap_delta,binary_test,holm

def main():
 p=argparse.ArgumentParser();p.add_argument('--native-matched-root',type=Path,required=True);p.add_argument('--dcd-sef-root',type=Path,required=True);p.add_argument('--dcd-prefix-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if a.output.exists():raise FileExistsError('Preserve prior stats')
 comparisons=[('DCD+Dense-SEF minus Native@x_D(q)',a.native_matched_root,a.dcd_sef_root,'cross_source'),('DCD+Dense-SEF minus DCD@x_D(q)',a.dcd_prefix_root,a.dcd_sef_root,'same_dcd_pool')]
 result=[];per=[]
 for name,broot,aroot,kind in comparisons:
  group=[]
  for ds in ('hotpotqa','two_wiki','musique'):
   before,bc=read_results(broot/ds);after,ac=read_results(aroot/ds);ids=[x['query_id'] for x in before]
   if ids!=[x['query_id'] for x in after]:raise ValueError('Different IDs')
   bq=qa_metrics(broot/ds,ids);aq=qa_metrics(aroot/ds,ids);gm=gold(ds)
   for b,a2 in zip(before,after):
    if b['question']!=a2['question'] or len(b['final_context_passage_keys'])!=len(a2['final_context_passage_keys']):raise ValueError('Question/count mismatch')
    if kind=='same_dcd_pool' and b['merged_passage_keys']!=a2['merged_passage_keys']:raise ValueError('DCD pool mismatch')
   delta=np.array([aq[q]['answer']['token_f1']-bq[q]['answer']['token_f1'] for q in ids]);be=[evidence(b['final_context_passage_keys'],gm[b['query_id']]) for b in before];ae=[evidence(a2['final_context_passage_keys'],gm[a2['query_id']]) for a2 in after]
   fcrb=[x['fcr'] for x in be];fcra=[x['fcr'] for x in ae];recb=np.array([x['evidence_recall'] for x in be]);reca=np.array([x['evidence_recall'] for x in ae])
   row={
    'comparison':name,'comparison_kind':kind,'dataset':ds,'n':len(ids),
    'f1_delta':float(delta.mean()),'f1_bootstrap95ci':bootstrap_delta(delta,42,10000),
    'em_delta':float(np.mean([aq[q]['answer']['em']-bq[q]['answer']['em'] for q in ids])),
    'fcr_delta':float(np.mean(fcra)-np.mean(fcrb)),
    'evidence_recall_delta':float((reca-recb).mean()),
    'em_test':binary_test([bq[q]['answer']['em'] for q in ids],[aq[q]['answer']['em'] for q in ids]),
    'fcr_test':binary_test(fcrb,fcra),
    'f1_test':{'p':float(wilcoxon(delta,zero_method='wilcox',alternative='two-sided',method='approx').pvalue) if np.any(delta) else 1.0},
    'equal_count_verified':True,'sources':{'before':str((broot/ds).resolve()),'after':str((aroot/ds).resolve())}}
   group.append(row);per.extend({'comparison':name,'dataset':ds,'query_id':q,'f1_delta':float(d),'count':len(b['final_context_passage_keys'])} for q,d,b in zip(ids,delta,before))
  for metric in ('em_test','fcr_test','f1_test'):
   for row,pv in zip(group,holm([x[metric]['p'] for x in group])):row[metric]['holm_p']=pv
  result.extend(group)
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps({'results':result,'per_item':per,'statistical_policy':'Holm per comparison and metric across three datasets; bootstrap10000/seed42','interpretation':'equal count per question verified. Cross-source comparison uses distinct QA generation batches, so configured identity/candidate count match does not prove same live deployment revision. No noninferiority claim.'},indent=2));print(a.output)
if __name__=='__main__':main()
