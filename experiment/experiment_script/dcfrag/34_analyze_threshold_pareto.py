#!/usr/bin/env python3
"""Offline threshold quality-context-token Pareto analysis; no tuning or model calls."""
import argparse,json
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--summary',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--main-root',type=Path,required=True,help='Matching main2x2 full root for unfiltered baseline');p.add_argument('--reference-threshold',type=float,default=.2);p.add_argument('--max-relative-f1-drop',type=float,default=.02);a=p.parse_args()
 if a.output.exists():raise FileExistsError('Preserve prior analysis')
 x=json.loads(a.summary.read_text());out=[]
 for key,rows in x['families'].items():
  dataset,family=key.split('/');base_arm='native20' if family=='native' else 'dcd-all'
  baseline=json.loads((a.main_root/'full'/base_arm/dataset/'offline-metrics.json').read_text())
  base_k=baseline['resource_metrics']['context']['mean_count'];base_pt=baseline['resource_metrics']['tokens']['prompt_tokens']/baseline['completed_items']
  ref=next(r for r in rows if r['threshold']==a.reference_threshold);rf=ref['answer']['token_f1'];rk=ref['context']['mean_count'];rt=ref['context']['mean_estimated_tokens'];rp=ref['context'].get('mean_characters');rpt=ref['answer'].get('denominator') and ref.get('resource_prompt_tokens_mean')
  if rpt is None:
   rpt=ref.get('prompt_tokens_mean')
  if rpt is None: raise ValueError('Missing actual mean prompt token metric')
  for r in rows:
   f=r['answer']['token_f1'];delta=f-rf;relative=delta/rf
   r.update({'f1_delta_vs_ref':delta,'f1_relative_delta_vs_ref':relative,'f1_absolute_percentage_point_delta':100*delta,
     'context_reduction_vs_ref':1-r['context']['mean_count']/rk,'estimated_context_token_reduction_vs_ref':1-r['context']['mean_estimated_tokens']/rt,
     'actual_prompt_token_reduction_vs_ref':1-r['prompt_tokens_mean']/rpt,'context_reduction_vs_unfiltered':1-r['context']['mean_count']/base_k,'actual_prompt_token_reduction_vs_unfiltered':1-r['prompt_tokens_mean']/base_pt,'within_relative_f1_loss_budget':relative>=-a.max_relative_f1_drop})
  feasible=[r for r in rows if r['within_relative_f1_loss_budget']]
  selected=min(feasible,key=lambda r:(r['prompt_tokens_mean'],-r['answer']['token_f1'],r['threshold'])) if feasible else None
  out.append({'condition':key,'reference_threshold':a.reference_threshold,'reference_f1':rf,'reference_context_count':rk,'reference_estimated_context_tokens':rt,'reference_prompt_tokens_mean':rpt,'unfiltered_context_count':base_k,'unfiltered_prompt_tokens_mean':base_pt,
     'max_relative_f1_drop':a.max_relative_f1_drop,'selected_min_token_threshold_under_constraint':selected['threshold'] if selected else None,
     'selected':selected,'points':rows})
 payload={'conditions':out,'definition':'quality constraint uses relative F1 delta=(F1_tau-F1_ref)/F1_ref >= -max_relative_f1_drop. Absolute percentage-point delta is separately reported.',
   'selection_status':'post-hoc descriptive Pareto analysis on evaluation results; NOT a new deployed threshold or independent selection claim. Use separate validation/development protocol before changing deployment.'}
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(payload,indent=2));
 lines=['# Threshold quality-context-token Pareto analysis','','Constraint: relative F1 loss vs tau=.20 <=2%; values are post-hoc descriptive, not a deployment selection.','','| Condition | tau | EM | F1 | ΔF1 pp vs .20 | ΔF1 relative | Avg K | Estimated context tokens | Actual prompt tokens | K vs .20 | Prompt vs .20 | K vs unfiltered | Prompt vs unfiltered | E-R | FCR | Feasible |','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 for c in out:
  for r in c['points']:lines.append(f"| {c['condition']} | {r['threshold']:.2f} | {r['answer']['em']:.3f} | {r['answer']['token_f1']:.4f} | {r['f1_absolute_percentage_point_delta']:+.2f} | {100*r['f1_relative_delta_vs_ref']:+.2f}% | {r['context']['mean_count']:.3f} | {r['context']['mean_estimated_tokens']:.1f} | {r['prompt_tokens_mean']:.1f} | {100*r['context_reduction_vs_ref']:.2f}% | {100*r['actual_prompt_token_reduction_vs_ref']:.2f}% | {100*r['context_reduction_vs_unfiltered']:.2f}% | {100*r['actual_prompt_token_reduction_vs_unfiltered']:.2f}% | {r['evidence']['evidence_recall']:.4f} | {r['evidence']['cer']:.4f} | {'yes' if r['within_relative_f1_loss_budget'] else 'no'} |")
  if c['selected']:lines.append(f"| **{c['condition']} feasible min-token** | **{c['selected']['threshold']:.2f}** | | | | | | | | | | | **post-hoc only** |")
 (a.output.with_suffix('.md')).write_text('\n'.join(lines)+'\n');print(a.output)
if __name__=='__main__':main()
