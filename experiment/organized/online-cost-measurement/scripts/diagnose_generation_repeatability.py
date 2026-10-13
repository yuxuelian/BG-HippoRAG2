#!/usr/bin/env python3
"""Fixed-payload serial/concurrent diagnostics, loopback only, no Gold."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
from urllib.parse import urlparse

import pyarrow.parquet as pq
import requests
from qa_answer_protocol import extract_final_answer

OWNER = Path(__file__).resolve().parents[1]
ROOT = OWNER.parents[2]
CASES = (
    ('native-top5', '5a7eb9f355429934daa2fc53'),
    ('native-all', '5a75f0ea5542994ccc91866c'),
    ('dcd-sef', '5a760dcd5542994ccc9186a1'),
)
ENDPOINTS = {'pool': 'http://127.0.0.1:9999/v1', 'cuda0': 'http://127.0.0.1:12030/v1', 'cuda1': 'http://127.0.0.1:12031/v1'}


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def hash_obj(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run-id', default='fixed-payload-01')
    p.add_argument('--prepare-only', action='store_true')
    a = p.parse_args()
    if not all(c.isalnum() or c in '-_' for c in a.run_id):
        raise ValueError('Unsafe output name')
    out = OWNER / 'results' / a.run_id
    cases = []
    for arm, qid in CASES:
        source = ROOT / 'experiment/sef-budget-controls/results/full-budget-v1/full' / arm / 'hotpotqa'
        row = json.loads((source / 'results' / f'{qid}.json').read_text())
        identity = json.loads((source / 'identity.json').read_text())
        contract = json.loads((source / 'run-contract.json').read_text())
        keys = row['final_context_passage_keys']
        content = {}
        # Read only exact passage text, no vector/index/model loading.
        for shard in sorted((Path(contract['index_root']) / 'chunk_embeddings').glob('*.parquet')):
            for r in pq.read_table(shard, columns=['hash_id', 'content']).to_pylist():
                if r['hash_id'] in keys:
                    content[r['hash_id']] = r['content']
        if set(keys) != set(content):
            raise ValueError('Missing indexed text')
        gen = identity['generation']
        if gen['temperature'] != 0 or gen['max_tokens'] != 2000:
            raise ValueError('Unexpected reference config')
        extra = gen['extra_body']
        if extra['enable_thinking'] is not False or extra['chat_template_kwargs']['enable_thinking'] is not False:
            raise ValueError('Thinking must be disabled')
        prompt = ''.join(f'Wikipedia Title: {content[k]}\n\n' for k in keys) + f'Question: {row["question"]}\nAnswer: '
        payload = {'model': gen['chat_model'], 'temperature': gen['temperature'], 'max_tokens': gen['max_tokens'],
                   **extra, 'messages': [{'role': 'system', 'content': identity['system_prompt']}, {'role': 'user', 'content': prompt}]}
        cases.append({'arm': arm, 'query_id': qid, 'payload': payload, 'payload_sha256': hash_obj(payload),
                      'reference_source': str(source), 'reference_answer': row['answer']})
    manifest = {'purpose': 'generation reproducibility diagnosis, no Gold, no tuning',
                'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'cases': cases, 'endpoints': ENDPOINTS, 'serial_repeats': 3, 'concurrent_repeats': 5,
                'planned_new_calls_maximum': 72}
    old = out / 'manifest.json'
    if old.exists() and json.loads(old.read_text()) != manifest:
        raise ValueError('Do not mix changed contracts')
    atomic(old, manifest)
    if a.prepare_only:
        print(json.dumps({'prepared': len(cases), 'planned_calls': 72, 'output': str(out)}))
        return
    for name, url in ENDPOINTS.items():
        if urlparse(url).hostname not in ('127.0.0.1', 'localhost', '::1'):
            raise ValueError('No nonlocal calls')
        r = requests.get(url + '/models', timeout=10); r.raise_for_status()
        atomic(out / f'live-models-{name}.json', r.json())
        for case in cases:
            def one(mode, index):
                path = out / 'items' / f'{name}-{case["arm"]}-{mode}-{index}.json'
                if path.exists():
                    row = json.loads(path.read_text())
                    if row['status'] == 'success' and row['payload_sha256'] == case['payload_sha256']:
                        return row
                    raise ValueError('Invalid reusable call')
                started = time.perf_counter()
                request_id = path.stem
                atomic(out / 'attempts' / f'{request_id}.json', {'status': 'started', 'request_id': request_id,
                       'payload_sha256': case['payload_sha256'], 'timestamp': datetime.now(timezone.utc).isoformat()})
                response = requests.post(url + '/chat/completions', json=case['payload'], timeout=180)
                response.raise_for_status()
                body = response.json()
                raw = body['choices'][0]['message']['content']
                meta = {**body.get('usage', {}), 'finish_reason': body['choices'][0]['finish_reason']}
                answer, protocol = extract_final_answer(raw, meta)
                row = {'status': 'success', 'request_id': request_id, 'endpoint': url, 'route': name,
                       'arm': case['arm'], 'query_id': case['query_id'], 'mode': mode, 'replicate': index,
                       'payload_sha256': case['payload_sha256'], 'seconds': time.perf_counter() - started,
                       'answer': answer, 'answer_protocol': protocol, 'raw_response': body,
                       'response_headers': {k: v for k, v in response.headers.items() if k.lower() in ('server', 'x-request-id', 'x-backend', 'x-model')},
                       'reference_answer': case['reference_answer'], 'runtime_gold_access': 'none'}
                atomic(path, row)
                print(name, case['arm'], mode, index, answer, flush=True)
                return row
            for i in range(3):
                one('serial', i)
            with ThreadPoolExecutor(max_workers=5) as ex:
                list(ex.map(lambda i: one('concurrent', i), range(5)))
    rows = [json.loads(p.read_text()) for p in sorted((out / 'items').glob('*.json'))]
    if len(rows) != 72:
        raise ValueError('Incomplete 72-call diagnosis')
    groups = []
    for route in ENDPOINTS:
        for arm, _ in CASES:
            for mode in ('serial', 'concurrent'):
                g = [r for r in rows if r['route'] == route and r['arm'] == arm and r['mode'] == mode]
                groups.append({'route': route, 'arm': arm, 'mode': mode, 'n': len(g),
                               'answers': dict(Counter(r['answer'] for r in g)),
                               'payload_sha256': g[0]['payload_sha256'],
                               'reference_answer': g[0]['reference_answer']})
    atomic(out / 'summary.json', {'calls_completed': 72, 'failed': 0, 'groups': groups,
            'tokens': {k: sum(r['raw_response'].get('usage', {}).get(k, 0) for r in rows) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens')},
            'no_quality_selection': True})
    print(out / 'summary.json')


if __name__ == '__main__':
    main()
