#!/usr/bin/env python3
"""Offline-only comprehensive collection/audit of completed full 2x2 artifacts."""
import argparse
import csv
import hashlib
import json
import statistics
import yaml
from collections import Counter
from pathlib import Path
from score_end_to_end_full import gold_evidence, evidence_metrics

DATASETS=('hotpotqa','two_wiki','musique')
ARMS=('native20','native20-sef','dcd-all','dcd-sef')
ROOT=Path(__file__).resolve().parents[3]


def mean(xs):
    return statistics.mean(xs) if xs else 0.0


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);args=ap.parse_args()
    root=args.root.resolve();target=root/'collected-metrics';target.mkdir(exist_ok=True)
    records=[];metrics_full={};all_runtime={};audit_errors=[]
    for ds in DATASETS:
        gold=gold_evidence(ds)
        canonical=[json.loads(line)['id'] for line in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines() if line.strip()][:1000]
        for arm in ARMS:
            path=root/'full'/arm/ds;summary=json.loads((path/'offline-metrics.json').read_text())
            per={x['query_id']:x for x in map(json.loads,(path/'per-query-metrics.jsonl').read_text().splitlines())}
            runtime={x['query_id']:x for x in (json.loads(p.read_text()) for p in (path/'results').glob('*.json'))}
            assert len(runtime)==len(per)==1000 and set(runtime)==set(canonical)==set(per)
            assert summary['completed_items']==1000 and summary['failed_items']==0
            assert all(x['status']=='completed' for x in runtime.values())
            assert not list((path/'failed').glob('*.json'))
            all_runtime[(ds,arm)]=runtime
            row={'dataset':ds,'arm':arm,'n':1000,'em':mean([x['answer']['em'] for x in per.values()]),'token_f1':mean([x['answer']['token_f1'] for x in per.values()])}
            for metric in ('em','token_f1'):
                assert abs(row[metric]-summary['answer_metrics'][metric])<1e-10
            pre_recall=[];post_recall=[];pre_fcr=[];post_fcr=[]
            removed_gold=[];removed_nongold=[];pre_nongold=[];post_nongold=[];pre_gold=[];post_gold=[]
            pre_counts=[];post_counts=[];fallback=0;format_violations=0;retried_items=0;cache_hits=0;legacy=0;scopes=Counter();kvals={}
            for mode in ('pre','post'):
                for k in (1,2,5):kvals[f'{mode}_recall_at_{k}']=[]
                kvals[f'{mode}_coverage_at_5']=[];kvals[f'{mode}_full_support_at_5']=[]
            for qid in canonical:
                x=runtime[qid];g=gold[qid];pre=x['merged_passage_keys'];post=x.get('final_context_passage_keys',x.get('sef_filtered_passage_keys',pre))
                assert x['context_count']==len(post) and 1<=len(post)<=len(pre)<=20
                assert [key for key in pre if key in set(post)]==post
                if not arm.startswith('dcd'):assert len(pre)==20
                if not arm.endswith('sef'):assert pre==post
                else:
                    assert len(x['sef_scores'])==len(pre)
                    assert [s['passage_key'] for s in x['sef_scores']]==pre
                if 'pre_filter_context_count' in x:
                    assert x['pre_filter_context_count']==len(pre) and x['post_filter_context_count']==len(post)
                    assert x['filtered_context_count']==len(pre)-len(post)
                else:legacy+=1
                pre_counts.append(len(pre));post_counts.append(len(post))
                pm=evidence_metrics(pre,g);fm=evidence_metrics(post,g)
                pre_recall.append(pm['evidence_recall']);post_recall.append(fm['evidence_recall']);pre_fcr.append(pm['cer']);post_fcr.append(fm['cer'])
                removed=set(pre)-set(post)
                removed_gold.append(len(removed&g));removed_nongold.append(len(removed-g))
                pre_nongold.append(len(set(pre)-g));post_nongold.append(len(set(post)-g))
                pre_gold.append(len(set(pre)&g));post_gold.append(len(set(post)&g))
                for mode,keys in [('pre',pre),('post',post)]:
                    for k in (1,2,5):kvals[f'{mode}_recall_at_{k}'].append(evidence_metrics(keys[:k],g)['evidence_recall'])
                    kvals[f'{mode}_coverage_at_5'].append(evidence_metrics(keys[:5],g)['evidence_recall'])
                    kvals[f'{mode}_full_support_at_5'].append(evidence_metrics(keys[:5],g)['cer'])
                fallback+=bool(x.get('sef_empty_context_fallback'))
                protocol=x.get('qa',{}).get('answer_protocol','legacy_unrecorded')
                format_violations+=protocol in ('explicit_final_answer_field_after_noncompliant_preamble','explicit_answer_with_format_violation')
                retried_items+=x.get('runtime',{}).get('query_attempts',1)>1
                cache_hits+=bool(x.get('qa',{}).get('cache_hit'))
                scopes[x.get('cost_scope','legacy_unrecorded')]+=1
            row.update({'pre_context':mean(pre_counts),'post_context':mean(post_counts),'removed_context':mean(pre_counts)-mean(post_counts),'context_reduction_fraction':1-sum(post_counts)/sum(pre_counts),
                        'pre_evidence_recall':mean(pre_recall),'post_evidence_recall':mean(post_recall),'pre_fcr':mean(pre_fcr),'post_fcr':mean(post_fcr),
                        'post_evidence_precision':mean([evidence_metrics(runtime[q]['final_context_passage_keys'] if 'final_context_passage_keys' in runtime[q] else runtime[q].get('sef_filtered_passage_keys',runtime[q]['merged_passage_keys']),gold[q])['evidence_precision'] for q in canonical]),
                        'removed_gold_passage_occurrences':sum(removed_gold),'removed_nongold_passage_occurrences':sum(removed_nongold),
                        'gold_retention_fraction':sum(post_gold)/sum(pre_gold) if sum(pre_gold) else None,
                        'nongold_deletion_fraction':sum(removed_nongold)/sum(pre_nongold) if sum(pre_nongold) else None,
                        'nongold_deletion_precision':sum(removed_nongold)/(sum(removed_nongold)+sum(removed_gold)) if sum(removed_gold)+sum(removed_nongold) else None,
                        'empty_fallback_items':fallback,'format_violation_items':format_violations,'successful_items_with_retries':retried_items,'qa_cache_hit_items':cache_hits,
                        'legacy_items_missing_explicit_count_fields':legacy})
            row.update({key:mean(value) for key,value in kvals.items()})
            resources=summary['resource_metrics'];row.update(resources['tokens'])
            row.update({'recorded_qa_calls':resources['llm_calls']['qa_calls'],'recorded_dense_reranker_calls':resources['llm_calls']['dense_reranker_calls'],
                        'mean_context_characters':resources['context']['mean_characters'],'mean_estimated_context_tokens':resources['context']['mean_estimated_tokens'],
                        'mean_item_seconds':resources['latency_seconds']['total_mean'],'p50_item_seconds':resources['latency_seconds']['total_p50'],'p95_item_seconds':resources['latency_seconds']['total_p95'],
                        'sum_item_seconds_not_walltime':resources['latency_seconds']['total_sum'],'mean_qa_seconds':resources['latency_seconds']['qa_mean'],
                        'cost_scope':'candidate_snapshot_replay' if arm.endswith('sef') else 'end_to_end','completed':1000,'failed':0,'duplicate':0,'runtime_gold_access':'none'})
            records.append(row);metrics_full[f'{ds}/{arm}']={'offline_summary':summary,'computed':row,'recorded_cost_scopes':dict(scopes)}
    pairs=[]
    for ds in DATASETS:
        for source,filtered in [('native20','native20-sef'),('dcd-all','dcd-sef')]:
            before=all_runtime[(ds,source)];after=all_runtime[(ds,filtered)]
            assert all(before[q]['merged_passage_keys']==after[q]['merged_passage_keys'] for q in before)
            b=next(x for x in records if x['dataset']==ds and x['arm']==source);a=next(x for x in records if x['dataset']==ds and x['arm']==filtered)
            pairs.append({'dataset':ds,'comparison':filtered+' minus '+source,'same_ordered_candidates':True,'em_delta':a['em']-b['em'],'f1_delta':a['token_f1']-b['token_f1'],
                          'evidence_recall_delta':a['post_evidence_recall']-b['post_evidence_recall'],'fcr_delta':a['post_fcr']-b['post_fcr'],
                          'context_reduction_fraction':a['context_reduction_fraction'],'prompt_token_reduction_fraction':1-a['prompt_tokens']/b['prompt_tokens'],
                          'gold_retention_fraction':a['gold_retention_fraction'],'nongold_deletion_fraction':a['nongold_deletion_fraction'],
                          'removed_gold_passage_occurrences':a['removed_gold_passage_occurrences'],'removed_nongold_passage_occurrences':a['removed_nongold_passage_occurrences']})
    macro={arm:{key:mean([x[key] for x in records if x['arm']==arm]) for key in ('em','token_f1','post_evidence_recall','post_fcr','pre_context','post_context')} for arm in ARMS}
    deployment={arm:yaml.safe_load((root/'configs'/f'{arm}.yaml').read_text())['modules']['sef'] for arm in ('native20-sef','dcd-sef')}
    recovery_items=sum(bool(x.get('conditional_fallback')) for rows in all_runtime.values() for x in rows.values())
    caveats=[
      'All EM/F1/evidence aggregates use the full 1000 per dataset/arm; completed=12000, failed=0.',
      'SEF arms replay exactly matching ordered upstream candidate keys. Their item latency excludes upstream retrieval and is NOT an end-to-end speedup measurement.',
      'Recorded calls/tokens come from final successful item artifacts. Earlier failed attempts, old overwritten diagnostics and upstream service work are not a complete billing/token ledger.',
      'Sum of item runtime is not wall-clock runtime under concurrency. Execution was resumed across outages, and worker count changed from 5 to 8.',
      'First 100 items per arm were reused from smoke100 and have earlier trace schema. Inference model/checkpoint service deployments changed operationally; artifact manifests do not prove identical underlying QA server weights across every restart.',
      'Answer parser evolved during the run. Explicit final fields and long normal-stop answers are scored as predictions; format violations are recorded where available. Older trace schema may undercount these violations.',
      'Non-gold passage removal is a label-based proxy for noise suppression, not proof those passages are semantically irrelevant.',
      'SEF threshold/checkpoint are read from this run frozen module configs; never infer version from report filename.',
      f'Conditional structured recovery is explicitly marked in {recovery_items} successful items; original failures remain in failure-history. Successful token aggregates exclude historical failed attempts.',
      'Recall@k is macro gold-passage recall within the first k ordered contexts. coverage@5 is the same passage-level recall convention; full_support@5 means all gold passages appear within first 5.',
      'All three dataset means have equal weight in macro summaries. Evidence data is read only offline by this collector.'
    ]
    audit={'completed_items':12000,'failed_items':0,'duplicate_items':0,'canonical_ids_checked':True,'paired_ordered_candidates_checked':True,'filter_counts_checked':True,'answer_aggregates_recomputed':True,'caveats':caveats}
    payload={'deployment':deployment,'conditional_recovery_items':recovery_items,'arms':records,'paired_deltas':pairs,'macro':macro,'audit':audit,'all_source_metrics':metrics_full}
    (target/'all-metrics.json').write_text(json.dumps(payload,indent=2))
    for name,rows in [('arms.csv',records),('paired-deltas.csv',pairs)]:
        with (target/name).open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    lines=['# Full 2x2 SEF ablation metrics','',f'SEF deployment (frozen configs): {json.dumps({arm:{k:spec[k] for k in ("checkpoint","threshold")} for arm,spec in deployment.items()})}. Each dataset/arm: 1000 questions.','','## Answer and evidence metrics','','| Dataset | Arm | EM | Token F1 | Evidence Recall | FCR | Evidence Precision | Context pre→post | Removed |','|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for x in records:lines.append(f"| {x['dataset']} | {x['arm']} | {x['em']:.4f} | {x['token_f1']:.4f} | {x['post_evidence_recall']:.4f} | {x['post_fcr']:.4f} | {x['post_evidence_precision']:.4f} | {x['pre_context']:.3f}→{x['post_context']:.3f} | {x['removed_context']:.3f} |")
    lines+=['','## Paired SEF tradeoffs','','| Dataset | Comparison | ΔEM (pp) | ΔF1 (pp) | Context reduction | Prompt token reduction | Gold retained | Non-gold deleted |','|---|---|---:|---:|---:|---:|---:|---:|']
    for x in pairs:lines.append(f"| {x['dataset']} | {x['comparison']} | {100*x['em_delta']:.2f} | {100*x['f1_delta']:.2f} | {100*x['context_reduction_fraction']:.2f}% | {100*x['prompt_token_reduction_fraction']:.2f}% | {100*x['gold_retention_fraction']:.2f}% | {100*x['nongold_deletion_fraction']:.2f}% |")
    lines+=['','## Resources (recorded successful items only)','','| Dataset | Arm | Prompt tokens | Completion tokens | Total tokens | Mean context chars | Mean item seconds | P95 item seconds | Cost scope |','|---|---|---:|---:|---:|---:|---:|---:|---|']
    for x in records:lines.append(f"| {x['dataset']} | {x['arm']} | {x['prompt_tokens']} | {x['completion_tokens']} | {x['total_tokens']} | {x['mean_context_characters']:.1f} | {x['mean_item_seconds']:.2f} | {x['p95_item_seconds']:.2f} | {x['cost_scope']} |")
    lines+=['','## Audit limitations','']+['- '+s for s in caveats]
    lines+=['',f'Complete machine-readable metrics: {target}/all-metrics.json',f'Flat metrics: {target}/arms.csv',f'Paired deltas: {target}/paired-deltas.csv']
    (target/'report.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'macro':macro,'paired_deltas':pairs,'audit':audit},indent=2))
    print('REPORT',target/'report.md')

if __name__=='__main__':main()
