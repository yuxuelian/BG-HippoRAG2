#!/usr/bin/env python3
"""Offline DCD+Dense-SEF versus pure Native Top-5 paired statistics."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from scipy.stats import wilcoxon
from budget_control_runtime import ROOT
sys.path.insert(0,str(ROOT/'experiment/experiment_script/dcfrag-new-sef'))
from offline_analysis_common import read_results,qa_metrics,gold,evidence
from paired_statistics import bootstrap_delta,binary_test,holm

def main():
 p=argparse.ArgumentParser();p.add_argument('--native-top5-root',type=Path,required=True);p.add_argument('--dcd-sef-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if a.output.exists():raise FileExistsError('Preserve prior stats')
 rows=[]
 for ds in ('hotpotqa','two_wiki','musique'):
  b,bc=read_results(a.native_top5_root/ds);d,dc=read_results(a.dcd_sef_root/ds);ids=[x['query_id'] for x in b]
  if ids!=[x['query_id'] for x in d]:raise ValueError('IDs mismatch')
  bq=qa_metrics(a.native_top5_root/ds,ids);dq=qa_metrics(a.dcd_sef_root/ds,ids);gm=gold(ds)
  delta=np.array([dq[q]['answer']['token_f1']-bq[q]['answer']['token_f1'] for q in ids]);be=[evidence(x['final_context_passage_keys'],gm[x['query_id']]) for x in b];de=[evidence(x['final_context_passage_keys'],gm[x['query_id']]) for x in d]
  rows.append({'dataset':ds,'comparison':'DCD+Dense-SEF minus Native Top-5','n':1000,'em_delta':float(np.mean([dq[q]['answer']['em']-bq[q]['answer']['em'] for q in ids])),'f1_delta':float(delta.mean()),'f1_bootstrap95ci':bootstrap_delta(delta,42,10000),'fcr_delta':float(np.mean([x['fcr'] for x in de])-np.mean([x['fcr'] for x in be])),'evidence_recall_delta':float(np.mean([x['evidence_recall'] for x in de])-np.mean([x['evidence_recall'] for x in be])),'em_test':binary_test([bq[q]['answer']['em'] for q in ids],[dq[q]['answer']['em'] for q in ids]),'fcr_test':binary_test([x['fcr'] for x in be],[x['fcr'] for x in de]),'f1_test':{'p':float(wilcoxon(delta,zero_method='wilcox',alternative='two-sided',method='approx').pvalue) if np.any(delta) else 1.0},'baseline':'pure Native HippoRAG Top-5','cost_fairness':'not equal context count; primary system baseline comparison, not dynamic-budget fairness comparison'})
 for metric in ('em_test','fcr_test','f1_test'):
  for r,pv in zip(rows,holm([x[metric]['p'] for x in rows])):r[metric]['holm_p']=pv
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps({'results':rows,'statistical_policy':'bootstrap10000 seed42; Holm per metric across datasets','interpretation':'Native Top-5 is original-system baseline. This is not an equal-context cost comparison; Native@x_D and DCD@x_D remain separate fairness controls.'},indent=2));print(a.output)
if __name__=='__main__':main()
