#!/usr/bin/env python3
"""Gold-after-runtime scorer and durable gate register."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics

from hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
from runner_support import ROOT

OWNER = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', required=True)
    p.add_argument('--arm', required=True)
    p.add_argument('--limit', type=int, choices=(1, 10, 100, 1000), required=True)
    p.add_argument('--run-id', default='measurement-01')
    a = p.parse_args()
    out = OWNER / 'results' / a.run_id / a.arm / a.dataset
    if not (out / f'closed-{a.limit}.json').exists():
        raise ValueError('Runtime not closed; no scoring permitted')
    contract = json.loads((out / 'contract.json').read_text())
    inputs = [json.loads(l) for l in Path(contract['runtime_input']).read_text().splitlines() if l.strip()][:a.limit]
    rows = [json.loads((out / 'items' / f'{r["id"]}.json').read_text()) for r in inputs]
    assert all(r['status'] == 'success' and r['fingerprint'] == contract['fingerprint'] for r in rows)
    gold_answers = {r['id']: r for r in [json.loads(l) for l in (ROOT / 'experiment/shared/00_1000_query' / f'{a.dataset}.jsonl').read_text().splitlines() if l.strip()]}
    answers = []
    for r in rows:
        g = gold_answers[r['query_id']]
        answer = g.get('answer', g.get('answers'))
        if answer is None:
            raise ValueError('Unknown gold answer schema')
        answers.append(answer if isinstance(answer, list) else [answer])
    predictions = [r['answer'] for r in rows]
    em = QAExactMatch().calculate_metric_scores(answers, predictions)[1]
    f1 = QAF1Score().calculate_metric_scores(answers, predictions)[1]
    gold_path = ROOT / 'experiment/shared/00_1000_query' / f'{a.dataset}.official_gold_evidence.jsonl'
    gold = {}
    for line in gold_path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            g = r.get('gold_evidence') or r.get('official_evidence') or {}
            gold[r['id']] = {'chunk-' + hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in g.get('evidence', [])}
    events = [json.loads(l) for l in (out / 'requests.jsonl').read_text().splitlines() if l.strip()]
    starts = {e['request_id'] for e in events if e['state'] == 'started'}
    responses = {e['request_id'] for e in events if e['state'] == 'responded'}
    errors = {e['request_id'] for e in events if e['state'] == 'error'}
    if starts - responses - errors:
        raise ValueError('Interrupted requests have unknown cost; this run is diagnostic-only')
    per = []
    for i, r in enumerate(rows):
        selected = r['final_context_passage_keys']; g = gold[r['query_id']]
        if not g:
            raise ValueError('Missing Gold evidence')
        e = {f'recall_at_{k}': len(set(selected[:k]) & g) / len(g) for k in (1, 2, 5)}
        e.update({'supporting_coverage_at_5': e['recall_at_5'], 'full_supporting_at_5': int(g <= set(selected[:5])),
                  'evidence_recall': len(set(selected) & g) / len(g), 'fcr': int(g <= set(selected))})
        per.append({'query_id': r['query_id'], 'em': float(em[i]['ExactMatch']), 'token_f1': float(f1[i]['F1']), **e})
    mean = lambda vs: statistics.mean(vs)
    usage = [u for r in rows for u in r['llm_usage']]
    metrics = {'dataset': a.dataset, 'arm': a.arm, 'n': a.limit, 'answer': {
                k: mean([r[k] for r in per]) for k in ('em', 'token_f1')},
               'evidence': {k: mean([r[k] for r in per]) for k in per[0] if k not in ('query_id', 'em', 'token_f1')},
               'resources': {'mean_latency_ms': {k: 1000 * mean([r['runtime'][k] for r in rows]) for k in rows[0]['runtime']},
                             'mean_context_count': mean([r['context_count'] for r in rows]),
                             'mean_context_characters': mean([r['context_characters'] for r in rows]),
                             'llm_calls': len(usage), 'sef_calls': sum(len(r['sef_probabilities']) for r in rows),
                             'dense_rerank_calls': a.limit if a.arm.startswith('dcd') else 0,
                             'tokens': {k: sum(u.get('metadata', {}).get(k, 0) for u in usage) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens')},
                             'scope': contract['cost_scope'], 'includes_initialization': False},
               'protocol': {'requested': a.limit, 'completed': len(rows), 'failed': 0, 'duplicates': 0,
                            'runtime_gold_access': 'none', 'index_instances': 1,
                            'sef_fallback': sum(r['sef_fallback'] for r in rows),
                            'recognition_dense_fallback': sum(r['recognition_dense_fallback'] for r in rows),
                            'concurrent_queries_peak': max(sum(x['request_start'] <= r['request_start'] < x['request_end'] for x in rows) for r in rows),
                            'request_ledger_started': len(starts), 'request_ledger_responded': len(responses),
                            'request_ledger_errors': len(errors), 'warmup_included_in_latency': False,
                            'selected_fact_coverage': 'N/A: selected-fact gold annotations not provided'},
               'per_item': per, 'contract': contract['fingerprint']}
    target = out / f'metrics-{a.limit}.json'
    if target.exists():
        raise FileExistsError('Do not overwrite summary/register')
    target.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + '\n')
    register = ROOT / 'docs/rag-experiment-metrics-register.md'
    stage = f'smoke-{a.limit}' if a.limit != 1000 else 'full'
    with register.open('a') as f:
        f.write(f'\n| {datetime.now(timezone.utc).isoformat()} | online-cost-{a.arm}-{a.dataset} | {stage} | {len(rows)}/{a.limit} | {target} | {out} | {contract["source_commit"]}; {contract["fingerprint"]} | measured; quality/protocol audit pending |\n')
    print(json.dumps({k: v for k, v in metrics.items() if k != 'per_item'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
