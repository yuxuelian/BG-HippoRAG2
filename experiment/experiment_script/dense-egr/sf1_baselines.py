"""Semantic-F1 (SF1) for the three baseline runs used by the manuscript main table.

For every baseline x dataset arm:
  * read that baseline's own 1000-question run outputs (per-item answers),
  * recompute EM with the project's unified scorer and assert it matches the
    number reported in the manuscript row,
  * judge only the EM=0 items with the baseline's own ``ds_llm`` configuration
    from ``baseline/<NAME>/experiment/shared/common_config/common_config.yaml``,
  * aggregate SF1 = (EM hits + sum of partial judge scores) / N.

Arms are run serially; each arm uses a fixed worker count (default 2).
Judge calls are cached per item with a contract hash, so reruns never re-bill.
"""
import argparse, hashlib, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx, yaml

ROOT = Path(__file__).resolve().parents[3]
PAPER = ROOT.parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'evaluation'))
from semantic_evaluate import PROMPT, judge_messages, validate  # noqa: E402

DATA_ROOT = ROOT
GOLD = DATA_ROOT / 'experiment/shared/00_1000_query'
OUTPUT = DATA_ROOT / 'experiment/experiment_results/sf1-baselines'
BASELINES = ('HippoRAG', 'CatRAG', 'PropRAG')
DATASETS = ('hotpotqa', 'two_wiki', 'musique')

# Per-run provenance: the exact artifacts whose EM/F1 appear in the manuscript main table.
SOURCES = {
    'HippoRAG': {
        'kind': 'items',
        'root': 'DCF-RAG/experiment/experiment_results/unified-qa-full-01/{ds}/native-top5/items',
        'reported_em': {'hotpotqa': 0.563, 'two_wiki': 0.552, 'musique': 0.270},
        'note': 'HippoRAG2 row of the main table (unified Native Top-5 run)',
    },
    'CatRAG': {
        'kind': 'traces',
        'root': 'baseline/CatRAG/experiment/experiment_results/catrag_baseline/'
                'catrag-qwen35-9b-bgem3-node-summary-full-2026-09-27/{ds}/runtime-traces.jsonl',
        'reported_em': {'hotpotqa': 0.581, 'two_wiki': 0.528, 'musique': 0.294},
        'note': 'CatRAG row of the main table',
    },
    'PropRAG': {
        'kind': 'items',
        'root': 'baseline/PropRAG/experiment/experiment_results/proprag-main-2026-10-10/'
                'concurrent-C1-f9b6ff6/full-all-C1/{ds}/items',
        'reported_em': {'hotpotqa': 0.590, 'two_wiki': 0.525, 'musique': 0.287},
        'note': 'PropRAG row of the main table',
    },
}


def load(p):
    return json.loads(Path(p).read_text())


def atomic(p, x):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix('.tmp')
    t.write_text(json.dumps(x, ensure_ascii=False, indent=2) + '\n')
    t.replace(p)


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def exact_match(prediction, gold_answers):
    from hipporag.evaluation.qa_eval import QAExactMatch
    return float(QAExactMatch().calculate_metric_scores([gold_answers], [prediction])[0]['ExactMatch'])


def gold_table(dataset):
    rows = [json.loads(l) for l in (GOLD / f'{dataset}.official_gold_evidence.jsonl').read_text().splitlines()]
    return {r['id']: r for r in rows}


def load_predictions(baseline, dataset):
    spec = SOURCES[baseline]
    rel = spec['root'].format(ds=dataset)
    path = PAPER / rel
    if spec['kind'] == 'items':
        files = sorted(path.glob('*.json'))
        preds = {}
        for f in files:
            x = load(f)
            preds[str(x['query_id'])] = {'question': x['question'], 'prediction': x['answer'], 'source_file': str(f)}
    else:
        preds = {}
        for line in path.read_text().splitlines():
            x = json.loads(line)
            preds[str(x['id'])] = {'question': x['question'], 'prediction': x['answer'], 'source_file': str(path)}
    return preds, path


def judge_config(baseline):
    cfg_path = PAPER / f'baseline/{baseline}/experiment/shared/common_config/common_config.yaml'
    cfg = yaml.safe_load(cfg_path.read_text())['model']['ds_llm']
    env_file = DATA_ROOT / 'experiment/shared/common_config/.env'
    env = {}
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                env[k.strip()] = v.strip().strip('"\'')
    key = cfg.get('api_key') or ''
    if key.startswith('${') and key.endswith('}'):
        key = env.get(key[2:-1]) or os.environ.get(key[2:-1], '')
    elif key.startswith('$'):
        key = env.get(key[1:]) or os.environ.get(key[1:], '')
    if not key:
        raise ValueError(f'missing API key for {baseline}')
    identity = {'baseline': baseline, 'config_path': str(cfg_path), 'config_sha256': sha256_file(cfg_path),
                'api_base': cfg['api_base'], 'chat_model': cfg['chat_model'],
                'temperature': cfg.get('temperature', 0), 'max_tokens': int(cfg['max_tokens']),
                'api_mode': cfg.get('api_mode', 'chat'), 'extra_body': cfg.get('extra_body') or {},
                'timeout': float(cfg.get('timeout', 6000))}
    return cfg, key, identity


def arm(baseline, dataset, workers, execute, approved_new_calls, max_calls=0):
    out = OUTPUT / baseline / dataset
    gold = gold_table(dataset)
    preds, source_path = load_predictions(baseline, dataset)
    assert set(preds) == set(gold), f'{baseline}/{dataset}: id mismatch {len(preds)} vs {len(gold)}'
    cfg, key, identity = judge_config(baseline)
    jobs, records = [], []
    for qid in sorted(preds):
        g = gold[qid]
        p = preds[qid]
        em = exact_match(p['prediction'], g['answers'])
        data = {'question': p['question'], 'gold_answers': g['answers'], 'prediction': p['prediction'],
                'official_evidence': g['gold_evidence']['evidence']}
        contract = digest({'data': data, 'judge': identity, 'prompt_template': PROMPT,
                           'messages': judge_messages(data), 'source_file': p['source_file']})
        target = out / 'items' / f'{qid}.json'
        row = {'id': qid, 'baseline': baseline, 'dataset': dataset, 'em': em, 'contract': contract}
        if em:
            row.update(semantic_score=1.0, judge_called=False, category='exact_match')
            if execute:
                atomic(target, row)
        elif target.exists():
            cached = load(target)
            if cached['contract'] != contract:
                raise ValueError(f'judge cache contract drift: {target}')
            row = cached
        else:
            jobs.append((target, row, data))
        records.append(row)
    em_mean = sum(r['em'] for r in records) / len(records)
    reported = SOURCES[baseline]['reported_em'][dataset]
    assert abs(em_mean - reported) < 5e-4, f'{baseline}/{dataset}: EM {em_mean:.3f} != reported {reported}'
    if max_calls:
        jobs = jobs[:max_calls]
    print(json.dumps({'arm': f'{baseline}/{dataset}', 'n': len(records), 'em': round(em_mean, 4),
                      'em0': len(jobs), 'new_judge_calls': len(jobs), 'model': identity['chat_model'],
                      'endpoint': identity['api_base'], 'workers': workers}, ensure_ascii=False), flush=True)
    if not execute:
        return {'baseline': baseline, 'dataset': dataset, 'em': em_mean, 'planned_calls': len(jobs)}
    if len(jobs) > 20 and approved_new_calls < len(jobs):
        raise ValueError(f'external call budget approval required: {len(jobs)} calls planned')
    atomic(out / 'manifest.json', {'baseline': baseline, 'dataset': dataset, 'judge': identity,
                                   'source': str(source_path), 'source_kind': SOURCES[baseline]['kind'],
                                   'reported_em': reported, 'n': len(records), 'em': em_mean,
                                   'em0_judged': len(jobs), 'workers': workers,
                                   'prompt': PROMPT, 'automatic_retries': 0,
                                   'judge_cost_excluded_from_rag': True})

    def build_request(mode, item_data):
        body = {**identity['extra_body'], 'model': identity['chat_model'], 'temperature': 0,
                'max_tokens': identity['max_tokens'], 'messages': judge_messages(item_data)}
        if mode == 'fallback':
            body['enable_thinking'] = False
            body['chat_template_kwargs'] = {**(identity['extra_body'].get('chat_template_kwargs') or {}),
                                            'enable_thinking': False}
        return body

    def one(job):
        target, row, data = job
        request_path = out / 'requests' / target.name
        saved = load(request_path) if request_path.exists() else None
        attempts = int(saved.get('attempts', 0)) if saved else 0
        delay = 2.0
        while True:
            mode = 'configured' if attempts < 2 else 'fallback'
            req = build_request(mode, data)
            if saved and (saved.get('request') != req or saved.get('mode', 'configured') != mode):
                saved = None
            if saved is None:
                attempts += 1
                if attempts > 4:
                    row.update(semantic_score=None, category='judge_failed', judge_called=False,
                               reason='attempt budget exhausted', attempts=attempts)
                    atomic(target, row)
                    print(json.dumps({'judge_failed': row['id']}), flush=True)
                    return
                try:
                    with httpx.Client(timeout=identity['timeout']) as client:
                        response = client.post(identity['api_base'].rstrip('/') + '/chat/completions',
                                               headers={'Authorization': 'Bearer ' + key}, json=req)
                    status = response.status_code
                    body = response.json() if response.headers.get('content-type', '').startswith('application/json') else {'text': response.text}
                except (httpx.TransportError, httpx.TimeoutException) as exc:
                    atomic(request_path, {'status': 'retryable_transport', 'request': req, 'mode': mode,
                                          'attempts': attempts, 'error': repr(exc)})
                    print(json.dumps({'retry': 'transport', 'id': row['id'], 'attempt': attempts,
                                      'error': repr(exc)[:100]}), flush=True)
                    time.sleep(delay)
                    delay *= 2
                    continue
                if status == 200:
                    saved = {'status': 'responded', 'request': req, 'mode': mode,
                             'http_status': 200, 'response': body, 'attempts': attempts}
                    atomic(request_path, saved)
                elif status in (429, 500, 502, 503, 504):
                    atomic(request_path, {'status': 'retryable_http', 'request': req, 'mode': mode,
                                          'http_status': status, 'attempts': attempts, 'body': body})
                    print(json.dumps({'retry': status, 'id': row['id'], 'attempt': attempts}), flush=True)
                    time.sleep(delay)
                    delay *= 2
                    continue
                else:
                    raise ValueError(f'HTTP {status} for {row["id"]}: {str(body)[:200]}')
            r = saved['response']
            choice = r['choices'][0]
            text = (choice['message']['content'] or '').strip()
            if text.startswith('```'):
                text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
            parsed, parse_error = None, None
            if text.startswith('{'):
                try:
                    parsed = validate(json.loads(text))
                except (json.JSONDecodeError, ValueError) as exc:
                    parse_error = repr(exc)[:160]
            else:
                parse_error = f'non-JSON content (finish={choice.get("finish_reason")})'
            if parsed is not None:
                row.update(semantic_score=parsed['score'], category=parsed['category'],
                           reason=parsed['reason'], judge_called=True, judge_mode=saved.get('mode', 'configured'),
                           judge_usage=r.get('usage'), finish_reason=choice.get('finish_reason'),
                           attempts=attempts)
                atomic(target, row)
                print(json.dumps({'done': row['id'], 'arm': f'{baseline}/{dataset}',
                                  'score': parsed['score'], 'category': parsed['category'],
                                  'mode': saved.get('mode', 'configured')}, ensure_ascii=False), flush=True)
                return
            print(json.dumps({'retry': 'output', 'id': row['id'], 'attempt': attempts,
                              'mode': mode, 'error': parse_error}), flush=True)
            saved = None
            time.sleep(delay)
            delay *= 2

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for offset in range(0, len(jobs), workers):
            for future in [pool.submit(one, j) for j in jobs[offset:offset + workers]]:
                future.result()
    if max_calls:
        return {'baseline': baseline, 'dataset': dataset, 'debug_partial_calls': len(jobs)}
    return summarise(baseline, dataset)


def aggregate(rows, baseline, dataset):
    """SF1 = (EM hits + sum of partial judge scores) / N over successfully scored items."""
    failed = [r['id'] for r in rows if r.get('semantic_score') is None]
    scored = [r for r in rows if r.get('semantic_score') is not None]
    em0 = [r for r in scored if not r['em']]
    conflicts = [r['id'] for r in scored if r.get('category') == 'gold_conflict']
    em_mean = sum(r['em'] for r in scored) / len(scored) if scored else None
    sf1 = sum(r['semantic_score'] for r in scored) / len(scored) if scored else None
    kept = [r for r in scored if r.get('category') != 'gold_conflict']
    sf1_kept = sum(r['semantic_score'] for r in kept) / len(kept) if kept else None
    return {'baseline': baseline, 'dataset': dataset, 'n': len(scored),
            'expected_n': len(rows),
            'em': em_mean,
            'sf1': sf1,
            'sf1_pct': None if sf1 is None else round(sf1 * 100, 1),
            'sf1_excluding_gold_conflicts': sf1_kept,
            'sf1_excluding_gold_conflicts_pct': None if sf1_kept is None else round(sf1_kept * 100, 1),
            'gold_conflict_n': len(conflicts),
            'gold_conflicts': conflicts,
            'judge_failed_n': len(failed),
            'judge_failed_ids': failed,
            'em0_n': len(em0),
            'em0_semantic_mean': (sum(r['semantic_score'] for r in em0) / len(em0)) if em0 else None,
            'partial_credit_gain_pct': None if (sf1 is None or em_mean is None) else round((sf1 - em_mean) * 100, 2),
            'official_aggregate_valid': not conflicts and not failed,
            'judge_calls': sum(1 for r in rows if r.get('judge_called')),
            'thinking_disabled_fallbacks': sum(1 for r in rows if r.get('judge_mode') == 'fallback'),
            'metric': 'SF1 = (EM hits + sum of partial judge scores) / N; not token-F1'}


def summarise(baseline, dataset):
    out = OUTPUT / baseline / dataset
    rows = [load(p) for p in sorted((out / 'items').glob('*.json'))]
    assert len(rows) == 1000, f'incomplete arm {baseline}/{dataset}: {len(rows)}'
    summary = aggregate(rows, baseline, dataset)
    atomic(out / 'summary.json', summary)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', choices=BASELINES)
    ap.add_argument('--dataset', choices=DATASETS)
    ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--execute', action='store_true')
    ap.add_argument('--approved-new-calls', type=int, default=0)
    ap.add_argument('--max-calls', type=int, default=0, help='debug: judge at most N new items this invocation')
    a = ap.parse_args()
    if a.workers < 1:
        raise ValueError('workers must be positive')
    arms = [(b, d) for b in BASELINES for d in DATASETS]
    if a.baseline:
        arms = [x for x in arms if x[0] == a.baseline]
    if a.dataset:
        arms = [x for x in arms if x[1] == a.dataset]
    for baseline, dataset in arms:
        arm(baseline, dataset, a.workers, a.execute, a.approved_new_calls, a.max_calls)


if __name__ == '__main__':
    main()
