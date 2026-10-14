#!/usr/bin/env python3
"""Offline paired budget-control report; never selects/tunes K using Gold."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from budget_control_runtime import ROOT, owned_output, atomic

sys.path.insert(0, str(ROOT/'experiment/experiment_script/dcfrag-new-sef'))
from offline_analysis_common import read_results, qa_metrics
from paired_statistics import bootstrap_delta, binary_test


def compare(before_dir, after_dir):
    before, bc = read_results(before_dir)
    after, ac = read_results(after_dir)
    bi = json.loads((before_dir/'identity.json').read_text())
    ai = json.loads((after_dir/'identity.json').read_text())
    for key in ('dataset', 'family', 'limit', 'generation', 'system_prompt', 'index_fingerprint', 'text_sha256'):
        # Selected text differs across budgets; exact content identity is checked via same source index.
        if key != 'text_sha256' and bi[key] != ai[key]: raise ValueError(f'Non-comparable {key}')
    if bi['source_snapshot'] != ai['source_snapshot'] or bi['text_sha256'] != ai['text_sha256']:
        raise ValueError('Different source snapshot/text identity')
    if {bi['mode'], ai['mode']} == {'matched', 'sef'}:
        if bi['sef_snapshot'] != ai['sef_snapshot'] or any(b['reference_selected'] != a['reference_selected'] or b['reference_config'] != a['reference_config'] for b, a in zip(bi['inputs'], ai['inputs'])):
            raise ValueError('Different SEF budget references')
    if bc['index_fingerprint'] != ac['index_fingerprint']: raise ValueError('Different indexes')
    ids = [x['query_id'] for x in before]
    if ids != [x['query_id'] for x in after]: raise ValueError('Different ordered IDs')
    for b, a in zip(before, after):
        if b['question'] != a['question'] or b['merged_passage_keys'] != a['merged_passage_keys']:
            raise ValueError('Different question or candidate snapshot')
        if {bi['mode'], ai['mode']} == {'matched', 'sef'} and b['context_count'] != a['context_count']:
            raise ValueError('Per-query count matching failed')
    bq = qa_metrics(before_dir, ids); aq = qa_metrics(after_dir, ids)
    delta = np.array([aq[q]['answer']['token_f1']-bq[q]['answer']['token_f1'] for q in ids])
    summaries = {name: json.loads((d/'offline-metrics.json').read_text()) for name, d in [('before', before_dir), ('after', after_dir)]}
    return {'dataset': bi['dataset'], 'family': bi['family'], 'before_mode': bi['mode'], 'after_mode': ai['mode'],
            'n': len(ids), 'f1_delta': float(delta.mean()), 'paired_bootstrap95ci': bootstrap_delta(delta, 42, 10000),
            'em_test': binary_test([bq[q]['answer']['em'] for q in ids], [aq[q]['answer']['em'] for q in ids]),
            'exact_count_matched_items': sum(b['context_count'] == a['context_count'] for b, a in zip(before, after)),
            'metrics': summaries, 'sources': {'before': str(before_dir), 'after': str(after_dir)},
            'interpretation': 'Unadjusted descriptive paired interval/test; no noninferiority margin or familywise significance claim. Equal count is not equal token budget. Costs are QA replay only; upstream retrieval and SEF budget oracle costs excluded.',
            'model_revision': 'Not established by model name; service name preflight is not revision pinning.'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--before', type=Path, required=True)
    p.add_argument('--after', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    before = owned_output(a.before, []); after = owned_output(a.after, [])
    output = owned_output(a.output, [before, after])
    if output.exists(): raise FileExistsError('Preserve prior summary')
    report = compare(before, after)
    output.parent.mkdir(parents=True, exist_ok=True); atomic(output, report)
    print(output)


if __name__ == '__main__': main()
