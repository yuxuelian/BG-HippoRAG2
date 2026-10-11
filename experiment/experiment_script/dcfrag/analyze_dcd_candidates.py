#!/usr/bin/env python3
"""Offline DCD channel complementarity, Native-matched and candidate metrics."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from offline_analysis_common import DATASETS, read_results, gold, evidence, aggregate_evidence, write_outputs


def analyze(rows, gold_map):
    per_query = []; source_counts = Counter(); measures = defaultdict(list)
    for row in rows:
        qid = row['query_id']; g = gold_map[qid]
        if not g: raise ValueError(f'Empty gold set for {qid}')
        if not row['config'].get('dcd_enabled'): raise ValueError('Expected DCD-enabled result snapshot')
        native_rank = row['candidate_passage_keys']; native = row['graph_top10_passage_keys']
        raw = row['dense_candidate_top30_passage_keys']; dense = row['dense_rerank_top10_passage_keys']; merged = row['merged_passage_keys']
        if len(native_rank) < 20: raise ValueError('Native snapshot insufficient for Native20/matched')
        if native != native_rank[:10] or merged != list(dict.fromkeys(native + dense))[:20]:
            raise ValueError('DCD channel/merge ordering invariant violated')
        # Raw dense10 means PRE-reranker order, never its final top10.
        variants = {'native10': native, 'native20': native_rank[:20], 'dense_raw10': raw[:10],
                    'dense_rerank10': dense, 'dcd_merged': merged, 'native_matched': native_rank[:len(merged)]}
        metrics = {name: evidence(keys, g) for name, keys in variants.items()}
        for name, value in metrics.items(): measures[name].append(value)
        ns = set(native); ds = set(dense)
        sources = {'Both': sorted(g & ns & ds), 'NativeOnly': sorted((g & ns) - ds),
                   'DenseOnly': sorted((g & ds) - ns), 'Neither': sorted(g - ns - ds)}
        for name, keys in sources.items(): source_counts[name] += len(keys)
        per_query.append({'query_id': qid, 'gold_sources': sources, 'metrics': metrics,
                          'dense_completes_native_chain': bool(metrics['dcd_merged']['fcr'] and not metrics['native10']['fcr']),
                          'native_completes_dense_chain': bool(metrics['dcd_merged']['fcr'] and not metrics['dense_rerank10']['fcr'])})
    total = sum(source_counts.values())
    return {'n': len(rows), 'candidate_metrics': {k: aggregate_evidence(v) for k,v in measures.items()},
            'gold_passage_source_counts': dict(source_counts),
            'gold_passage_source_fractions': {k: v / total for k,v in source_counts.items()},
            'questions_with_dense_only_gold': sum(bool(x['gold_sources']['DenseOnly']) for x in per_query),
            'questions_completed_by_dense_addition': sum(x['dense_completes_native_chain'] for x in per_query),
            'questions_completed_by_native_addition': sum(x['native_completes_dense_chain'] for x in per_query),
            'semantics': 'Native20 and Native-matched derived from SAME DCD graph snapshot; no independent retrieval. CRecall is macro gold-passage recall. Source fractions use gold passage occurrences.'}, per_query


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--run-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    rows,contract=read_results(a.run_dir);summary,per_query=analyze(rows,gold(a.dataset));summary.update({'dataset':a.dataset,'source_run':str(a.run_dir.resolve()),'contract':contract,'model_calls':0})
    write_outputs(a.output,summary,per_query);print(a.output/'summary.json')
if __name__=='__main__':main()
