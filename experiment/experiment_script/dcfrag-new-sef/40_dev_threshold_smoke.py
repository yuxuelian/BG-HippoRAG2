#!/usr/bin/env python3
"""Fixed-prefix development threshold QA; pair pools, NOT retrieved test pools.
No DCD, no model loading, no threshold promotion, no silent retries.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import threading
import time

import requests
from qa_answer_protocol import extract_final_answer

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'SEF').is_dir() and (p / 'experiment').is_dir())
SYSTEM = 'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'
THRESHOLDS = {'dense': [0., .003, .009, .03], 'random': [0., .2, .569, .85]}


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    with temp.open('w') as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
        f.flush(); os.fsync(f.fileno())
    temp.replace(path)


def decision(candidates, threshold):
    selected = [c for c in candidates if c['score'] >= threshold]
    fallback = not selected
    return selected or [max(candidates, key=lambda c: c['score'])], fallback


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, choices=(1, 10, 100), required=True)
    parser.add_argument('--run-id', default='sef-threshold-development-repair01')
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    if not args.run_id or not all(c.isalnum() or c in '-_' for c in args.run_id) or args.workers < 1:
        raise ValueError('Invalid run/workers')
    owner = ROOT / 'experiment/experiment_results' / args.run_id
    if HERE != owner / 'scripts':
        raise ValueError('Execute only experiment-owned local script copy')
    source = ROOT / 'experiment/experiment_results/sef-threshold-development/inputs'
    runtime_path = source / 'runtime.json'
    inputs = json.loads(runtime_path.read_text())
    if len(inputs) != 100 or len({x['id'] for x in inputs}) != 100:
        raise ValueError('Registered development input differs')
    for item in inputs:
        if set(item) != {'id', 'dataset', 'question', 'candidates'}:
            raise ValueError('Runtime must not contain labels or answers')
        for candidates in item['candidates'].values():
            if not candidates or any(set(c) != {'id', 'text', 'score'} or not 0 <= c['score'] <= 1 for c in candidates):
                raise ValueError('Invalid candidate protocol')
    protocol = {'runtime_sha256': sha(runtime_path), 'script_sha256': sha(Path(__file__)),
                'qa_parser_sha256': sha(HERE / 'qa_answer_protocol.py'), 'thresholds': THRESHOLDS,
                'qa': {'endpoint': 'http://127.0.0.1:9999/v1', 'model': 'Qwen3.5-9B-AWQ-4bit',
                       'temperature': 0, 'max_tokens': 2000, 'enable_thinking': False,
                       'chat_template_kwargs': {'enable_thinking': False}},
                'system_prompt': SYSTEM, 'scope': 'curated validation pair pools; not real Native retrieval',
                'no_dcd': True, 'runtime_gold_access': 'none'}
    fingerprint = digest(protocol)
    contract_path = owner / 'contract.json'
    if contract_path.exists() and json.loads(contract_path.read_text()) != protocol:
        raise ValueError('Preserve changed contracts')
    atomic(contract_path, protocol)
    items = inputs[:args.limit]
    atomic(owner / f'plan-{args.limit}.json', {'fingerprint': fingerprint, 'n': args.limit,
           'ordered_ids_sha256': digest([i['id'] for i in items]), 'workers': args.workers,
           'max_qa_calls': args.limit * 8, 'thresholds': THRESHOLDS})
    if not args.execute:
        print(json.dumps({'n': args.limit, 'max_calls': args.limit * 8, 'owner': str(owner)})); return
    model_response = requests.get(protocol['qa']['endpoint'] + '/models', timeout=10, allow_redirects=False)
    model_response.raise_for_status()
    if protocol['qa']['model'] not in [x['id'] for x in model_response.json()['data']]:
        raise ValueError('Unexpected QA model')
    health = requests.get('http://127.0.0.1:9999/health', timeout=10, allow_redirects=False)
    health.raise_for_status()
    atomic(owner / f'preflight-{args.limit}.json', {'models': model_response.json(), 'pool_health': health.json()})
    ledger_lock = threading.Lock()
    ledger = owner / 'requests.jsonl'

    def record(event):
        with ledger_lock:
            with ledger.open('a') as f:
                f.write(json.dumps(event, ensure_ascii=False) + '\n'); f.flush(); os.fsync(f.fileno())

    for family, thresholds in THRESHOLDS.items():
        for tau in thresholds:
            out = owner / family / f'tau-{tau:.6f}'

            def one(item):
                target = out / 'items' / f'{item["id"]}.json'
                if target.exists():
                    existing = json.loads(target.read_text())
                    if existing.get('status') == 'success' and existing['fingerprint'] == fingerprint and existing['query_id'] == item['id']:
                        return
                    raise ValueError('Incompatible success file')
                candidates = item['candidates'][family]
                kept, fallback = decision(candidates, tau)
                prompt = ''.join(f'Wikipedia Title: {c["text"]}\n\n' for c in kept) + f'Question: {item["question"]}\nAnswer: '
                q = protocol['qa']
                payload = {'model': q['model'], 'temperature': q['temperature'], 'max_tokens': q['max_tokens'],
                           'enable_thinking': False, 'chat_template_kwargs': {'enable_thinking': False},
                           'messages': [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': prompt}]}
                payload_sha = digest(payload)
                # Reuse only already-successful identical payloads from the SAME frozen run.
                reuse = None
                for prior_tau in thresholds:
                    prior = owner / family / f'tau-{prior_tau:.6f}' / 'items' / target.name
                    if prior == target or not prior.exists():
                        continue
                    old = json.loads(prior.read_text())
                    if old.get('status') == 'success' and old['fingerprint'] == fingerprint and old['payload_sha256'] == payload_sha:
                        reuse = old; break
                start = time.perf_counter()
                request_id = f'{family}:{tau:.6f}:{item["id"]}'
                try:
                    if reuse:
                        body = reuse['raw_response']
                    else:
                        record({'state': 'started', 'request_id': request_id, 'payload_sha256': payload_sha})
                        response = requests.post(q['endpoint'] + '/chat/completions', json=payload, timeout=180, allow_redirects=False)
                        record({'state': 'responded', 'request_id': request_id, 'http_status': response.status_code,
                                'response': response.text})
                        response.raise_for_status(); body = response.json()
                    choice = body['choices'][0]
                    answer, answer_protocol = extract_final_answer(choice['message']['content'],
                        {**body.get('usage', {}), 'finish_reason': choice['finish_reason']})
                    atomic(target, {'status': 'success', 'fingerprint': fingerprint, 'query_id': item['id'],
                          'dataset': item['dataset'], 'answer': answer, 'answer_protocol': answer_protocol,
                          'raw_response': body, 'payload_sha256': payload_sha, 'family': family, 'threshold': tau,
                          'pre_count': len(candidates), 'post_count': len(kept), 'selected_ids': [c['id'] for c in kept],
                          'fallback': fallback, 'qa_calls': 0 if reuse else 1,
                          'reused_request': reuse['request_id'] if reuse else None, 'request_id': request_id,
                          'seconds': time.perf_counter() - start, 'runtime_gold_access': 'none'})
                except Exception as exc:
                    atomic(owner / 'failed' / (hashlib.sha256(request_id.encode()).hexdigest() + '.json'),
                           {'request_id': request_id, 'error': repr(exc), 'payload_sha256': payload_sha})
                    raise
            with ThreadPoolExecutor(max_workers=args.workers) as executor:
                for i in range(0, len(items), args.workers):
                    list(executor.map(one, items[i:i + args.workers]))
            atomic(out / f'closed-{args.limit}.json', {'status': 'closed', 'n': len(items)})
    # Read answers AND supporting-label sidecars only after all runtime conditions close.
    from hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    answers = json.loads((source / 'answers-offline-only.json').read_text())
    labels = {}
    for family, dataset in [('dense', ROOT / 'SEF/dataset/versions/v4/pairs/validation.jsonl'),
                            ('random', ROOT / 'SEF/dataset/controls/v4-random-negatives-seed43/pairs/validation.jsonl')]:
        labels[family] = {r['pair_id']: r['label'] for r in [json.loads(l) for l in dataset.read_text().splitlines() if l.strip()]}
    conditions = []
    for family, thresholds in THRESHOLDS.items():
        for tau in thresholds:
            out = owner / family / f'tau-{tau:.6f}'
            rows = [json.loads((out / 'items' / f'{item["id"]}.json').read_text()) for item in items]
            gold_answers = [answers[item['id']] for item in items]
            em = QAExactMatch().calculate_metric_scores(gold_answers, [r['answer'] for r in rows])[1]
            f1 = QAF1Score().calculate_metric_scores(gold_answers, [r['answer'] for r in rows])[1]
            evidence = []
            for item, row in zip(items, rows):
                gold = {c['id'] for c in item['candidates'][family] if labels[family][c['id']] == 1}
                selected = row['selected_ids']
                metrics = {'evidence_recall': len(gold & set(selected)) / len(gold), 'fcr': int(gold <= set(selected))}
                for k in (1, 2, 5):
                    metrics[f'recall_at_{k}'] = len(gold & set(selected[:k])) / len(gold)
                metrics['supporting_coverage_at_5'] = metrics['recall_at_5']
                metrics['full_supporting_at_5'] = int(gold <= set(selected[:5]))
                evidence.append(metrics)
            conditions.append({'family': family, 'threshold': tau, 'n': len(rows),
                'em': sum(r['ExactMatch'] for r in em) / len(rows), 'f1': sum(r['F1'] for r in f1) / len(rows),
                'evidence': {k: sum(e[k] for e in evidence) / len(rows) for k in evidence[0]},
                'context_delete_rate': 1 - sum(r['post_count'] for r in rows) / sum(r['pre_count'] for r in rows),
                'mean_context': sum(r['post_count'] for r in rows) / len(rows),
                'prompt_tokens_success_usage': sum(r['raw_response']['usage']['prompt_tokens'] for r in rows),
                'qa_calls': sum(r['qa_calls'] for r in rows), 'reused': sum(r['qa_calls'] == 0 for r in rows),
                'requested': len(items), 'completed': len(rows), 'failed': 0, 'duplicates': 0,
                'fallback': sum(r['fallback'] for r in rows), 'scope': protocol['scope'],
                'per_item': [{'query_id': item['id'], 'em': e['ExactMatch'], 'f1': f['F1']} for item, e, f in zip(items, em, f1)]})
    summary = {'status': 'completed', 'conditions': conditions, 'no_threshold_promoted': True,
               'fingerprint': fingerprint, 'scope': protocol['scope']}
    summary_path = owner / f'summary-{args.limit}.json'
    if summary_path.exists():
        raise FileExistsError('Preserve prior summary')
    atomic(summary_path, summary)
    with (ROOT / 'docs/rag-experiment-metrics-register.md').open('a') as f:
        f.write(f'\n- {datetime.now(timezone.utc).isoformat()} SEF threshold development smoke-{args.limit}: '
                f'{args.limit} questions x8 conditions; summary `{summary_path}`; frozen curated validation pools, '
                'QA+evidence+usage+accounting reported, no DCD/no test-set tuning/no threshold promotion.\n')
    print(json.dumps([{k: v for k, v in r.items() if k != 'per_item'} for r in conditions], indent=2))


if __name__ == '__main__':
    main()
