#!/usr/bin/env python3
"""Descriptive Native20 test-set sensitivity; fixed formal thresholds, no DCD.
HTTP-only client; new SEF scores, per-item recovery, no threshold promotion.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time

import pyarrow.parquet as pq
import requests
import yaml
from qa_answer_protocol import extract_final_answer
from sensitivity_format_recovery import recovery_payload, parse_recovery
from sef_selection import policy_from_config, protected_keys, select_with_protection

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'SEF').is_dir() and (p / 'experiment').is_dir())
SYSTEM = 'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'
GRID = {'dense': [0., .003, .009, .03], 'random': [0., .2, .569, .85]}


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def atomic(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix('.tmp')
    with tmp.open('w') as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n'); f.flush(); os.fsync(f.fileno())
    tmp.replace(p)


def select(scores, tau):
    result = [s['key'] for s in scores if s['probability'] >= tau]
    fallback = not result
    return result or [max(scores, key=lambda s: s['probability'])['key']], fallback


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', choices=('hotpotqa', 'two_wiki', 'musique'), required=True)
    p.add_argument('--model-family', choices=('dense', 'random'), required=True)
    p.add_argument('--limit', type=int, choices=(1, 10, 100, 1000), required=True)
    p.add_argument('--run-id', default='sef-test-sensitivity-01')
    p.add_argument('--endpoint', default='http://127.0.0.1:12005')
    p.add_argument('--workers', type=int, default=5)
    p.add_argument('--execute', action='store_true')
    p.add_argument('--resume-format-repair', action='store_true', help='Keep audited normal-request contract; add one capped-output recovery')
    a = p.parse_args()
    if a.workers < 1 or not all(c.isalnum() or c in '-_' for c in a.run_id): raise ValueError('Invalid run/workers')
    owner = ROOT / 'experiment/experiment_results' / a.run_id
    if Path(__file__).resolve().parent != owner / 'scripts': raise ValueError('Execute owning script copy only')
    if not a.endpoint.startswith('http://127.0.0.1:'): raise ValueError('Loopback service only')
    protocol = yaml.safe_load((owner / 'configs/selected_sef_models.yaml').read_text())
    policy = policy_from_config(protocol)
    spec = protocol['models'][a.model_family]
    checkpoint = Path(spec['checkpoint']).resolve()
    source = ROOT / 'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full/native20' / a.dataset
    cp = json.loads((source / 'run-contract.json').read_text())
    # Compare every sealed index identity, never write into the shared index.
    from runner_support import resolve_paths, index_fingerprint
    paths = resolve_paths(a.dataset)
    if cp['index_fingerprint'] != index_fingerprint(paths): raise ValueError('Candidate/shared index mismatch')
    raw = [json.loads(l) for l in paths['queries'].read_text().splitlines() if l.strip()]
    if any(set(r) - {'id', 'question', 'contexts'} for r in raw): raise ValueError('Unexpected runtime fields')
    inputs = []
    for item in raw[:a.limit]:
        row = json.loads((source / 'results' / f'{item["id"]}.json').read_text())
        if row['query_id'] != item['id'] or row['question'] != item['question'] or row['status'] != 'completed': raise ValueError('Source identity mismatch')
        if row['config']['dcd_enabled'] or row['config']['sef_enabled']: raise ValueError('Native unfiltered snapshot required')
        keys = row['merged_passage_keys']
        if len(keys) != 20 or len(set(keys)) != 20: raise ValueError('Require Native20 unique pool')
        inputs.append({'id': item['id'], 'question': item['question'], 'keys': keys,
                       'protected': protected_keys(keys, keys, [], policy)})
    if len(inputs) != a.limit: raise ValueError('Incomplete input prefix')
    texts = {}
    needed = {k for i in inputs for k in i['keys']}
    for shard in (Path(cp['index_root']) / 'chunk_embeddings').glob('*.parquet'):
        for row in pq.read_table(shard, columns=['hash_id', 'content']).to_pylist():
            if row['hash_id'] in needed: texts[row['hash_id']] = row['content']
    if set(texts) != needed: raise ValueError('Missing exact passage text')
    gen = {'endpoint': 'http://127.0.0.1:9999/v1', 'model': 'Qwen3.5-9B-AWQ-4bit', 'temperature': 0, 'max_tokens': 2000,
           'enable_thinking': False, 'chat_template_kwargs': {'enable_thinking': False}}
    contract = {'dataset': a.dataset, 'model_family': a.model_family, 'source': str(source),
                'source_contract_sha256': sha(source / 'run-contract.json'), 'index_fingerprint': cp['index_fingerprint'],
                'checkpoint': str(checkpoint), 'weights_sha256': sha(checkpoint / 'model.safetensors'),
                'runtime_sha256': sha(paths['queries']), 'tokenizer_sha256': sha(checkpoint / 'tokenizer.json'),
                'grid': GRID[a.model_family], 'formal_threshold': spec['threshold'], 'generation': gen,
                'script_sha256': sha(Path(__file__)), 'scope': 'test descriptive sensitivity only; no selection',
                'runtime_gold_access': 'none', 'max_length': 2048, 'sef_selection': policy,
                'selection_helper_sha256': sha(Path(__file__).with_name('sef_selection.py'))}
    fp = digest(contract)
    folder = owner / a.dataset / a.model_family
    old = folder / 'contract.json'
    if old.exists() and json.loads(old.read_text()) != contract:
        prior = json.loads(old.read_text())
        if not a.resume_format_repair or {k:v for k,v in prior.items() if k!='script_sha256'} != {k:v for k,v in contract.items() if k!='script_sha256'}:
            raise ValueError('Changed contract; use new run ID')
        atomic(folder/'format-repair-provenance.json', {'original_script_sha256':prior['script_sha256'],
               'repair_script_sha256':contract['script_sha256'], 'policy':'normal requests unchanged; one capped-response format recovery; no answer selection'})
        contract=prior; fp=digest(contract)
    else:
        atomic(old, contract)
    atomic(folder / f'plan-{a.limit}.json', {'n': a.limit, 'workers': a.workers, 'canonical_ids_sha256': digest([i['id'] for i in inputs]),
           'max_new_sef_requests': sum(len(i['keys'])-len(i['protected']) for i in inputs), 'max_qa_conditions': 4 * a.limit})
    if not a.execute: print(json.dumps({'status': 'planned', 'n': a.limit, 'folder': str(folder)})); return
    service = requests.get(a.endpoint + '/status', timeout=10); service.raise_for_status(); status = service.json()
    if status['checkpoint'] != str(checkpoint) or status.get('max_length') != 2048 or status.get('model_type') != 'modernbert': raise ValueError('SEF service identity mismatch')
    response = requests.get(gen['endpoint'] + '/models', timeout=10); response.raise_for_status()
    if gen['model'] not in [m['id'] for m in response.json()['data']]: raise ValueError('QA model mismatch')
    def score(item):
        target = folder / 'scores' / f'{item["id"]}.json'
        if target.exists():
            old = json.loads(target.read_text())
            if old['status'] == 'success' and old['fingerprint'] == fp: return
            raise ValueError('Invalid score recovery')
        scores = []
        for index, key in enumerate(k for k in item['keys'] if k not in set(item['protected'])):
            cid = f'{a.dataset}:{a.model_family}:{item["id"]}:{index}:{key}'
            r = requests.post(a.endpoint + '/score', json={'candidate_id': cid,
                'input_text': f'<question>{item["question"]}</question><context>{texts[key]}</context>', 'timeout_seconds': 90}, timeout=95)
            r.raise_for_status(); data = r.json()
            if data['candidate_id'] != cid or data['model_checkpoint'] != str(checkpoint): raise ValueError('Response mismatch')
            probability = float(data['probability'])
            if not 0 <= probability <= 1: raise ValueError('Invalid probability')
            scores.append({'key': key, 'probability': probability})
        atomic(target, {'status': 'success', 'fingerprint': fp, 'query_id': item['id'], 'scores': scores})
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i in range(0, len(inputs), a.workers): list(ex.map(score, inputs[i:i + a.workers]))
    for tau in GRID[a.model_family]:
        out = folder / f'tau-{tau:.6f}'
        def qa(item):
            target = out / 'items' / f'{item["id"]}.json'
            if target.exists():
                old = json.loads(target.read_text())
                if old['status'] == 'success' and old['fingerprint'] == fp: return
                raise ValueError('Invalid QA recovery')
            scores = json.loads((folder / 'scores' / target.name).read_text())['scores']
            keys, fallback = select_with_protection(item['keys'], item['protected'], scores, tau)
            prompt = ''.join(f'Wikipedia Title: {texts[k]}\n\n' for k in keys) + f'Question: {item["question"]}\nAnswer: '
            payload = {k: v for k, v in gen.items() if k != 'endpoint'}
            payload['messages'] = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': prompt}]
            phash = digest(payload); reuse = None
            for ptau in GRID[a.model_family]:
                prior = folder / f'tau-{ptau:.6f}' / 'items' / target.name
                if prior != target and prior.exists():
                    p = json.loads(prior.read_text())
                    if p['fingerprint'] == fp and p['payload_sha256'] == phash and p['status'] == 'success': reuse = p; break
            start = time.perf_counter()
            recovery = None
            if reuse:
                body = reuse['raw_response']
                answer = reuse['answer']; answer_protocol = reuse['answer_protocol']
            else:
                req = out / 'requests' / target.name
                if req.exists():
                    saved=json.loads(req.read_text())
                    if saved.get('payload_sha256')!=phash or saved.get('status')!='responded' or saved.get('http_status')!=200:
                        raise ValueError('Unresolved prior request; do not overwrite or discard cost')
                    body=json.loads(saved['raw'])
                else:
                    atomic(req, {'status': 'started', 'payload_sha256': phash})
                    r = requests.post(gen['endpoint'] + '/chat/completions', json=payload, timeout=180)
                    atomic(req, {'status': 'responded', 'payload_sha256': phash, 'http_status': r.status_code, 'raw': r.text})
                    r.raise_for_status(); body = r.json()
                choice = body['choices'][0]
                if choice.get('finish_reason')=='length':
                    repaired_payload=recovery_payload(payload,body)
                    recovery_file=out/'recovery-requests'/target.name
                    if recovery_file.exists():
                        saved=json.loads(recovery_file.read_text())
                        if saved.get('status')!='responded' or saved.get('http_status')!=200 or saved.get('payload_sha256')!=digest(repaired_payload):
                            raise ValueError('Recovery incomplete; never recursively retry')
                        recovery_body=json.loads(saved['raw'])
                    else:
                        atomic(recovery_file,{'status':'started','payload_sha256':digest(repaired_payload)})
                        r=requests.post(gen['endpoint']+'/chat/completions',json=repaired_payload,timeout=180)
                        atomic(recovery_file,{'status':'responded','payload_sha256':digest(repaired_payload),'http_status':r.status_code,'raw':r.text})
                        r.raise_for_status();recovery_body=r.json()
                    answer=parse_recovery(recovery_body);answer_protocol='one_structured_format_recovery'
                    recovery={'original_usage':body.get('usage',{}),'recovery_response':recovery_body}
                else:
                    answer, answer_protocol = extract_final_answer(choice['message']['content'], {**body.get('usage', {}), 'finish_reason': choice['finish_reason']})
            atomic(target, {'status': 'success', 'fingerprint': fp, 'query_id': item['id'], 'answer': answer,
                   'answer_protocol': answer_protocol, 'raw_response': body, 'keys': keys, 'fallback': fallback,
                   'protected_keys': item['protected'], 'scored_keys': [s['key'] for s in scores],
                   'sef_selection': policy, 'pre_count': 20, 'post_count': len(keys), 'qa_calls': 0 if reuse else (2 if recovery else 1),
                   'format_recovery': recovery,
                   'payload_sha256': phash, 'reused_request': reuse['payload_sha256'] if reuse else None,
                   'seconds': time.perf_counter() - start, 'context_characters': sum(len(texts[k]) for k in keys)})
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for i in range(0, len(inputs), a.workers): list(ex.map(qa, inputs[i:i + a.workers]))
        atomic(out / f'closed-{a.limit}.json', {'n': a.limit, 'status': 'closed'})
    # Gold only after completion of runtime for this family and prefix.
    from hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    answers = {}
    for line in (ROOT / 'experiment/shared/00_1000_query' / f'{a.dataset}.jsonl').read_text().splitlines():
        r = json.loads(line); value = r.get('answer', r.get('answers')); answers[r['id']] = value if isinstance(value, list) else [value]
    gold = {}
    for line in (ROOT / 'experiment/shared/00_1000_query' / f'{a.dataset}.official_gold_evidence.jsonl').read_text().splitlines():
        r = json.loads(line); block = r.get('gold_evidence') or r.get('official_evidence')
        gold[r['id']] = {'chunk-' + hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in block['evidence']}
    conditions = []
    for tau in GRID[a.model_family]:
        out = folder / f'tau-{tau:.6f}'
        rows = [json.loads((out / 'items' / f'{i["id"]}.json').read_text()) for i in inputs]
        em = QAExactMatch().calculate_metric_scores([answers[i['id']] for i in inputs], [r['answer'] for r in rows])[1]
        f1 = QAF1Score().calculate_metric_scores([answers[i['id']] for i in inputs], [r['answer'] for r in rows])[1]
        evid = []
        for item, row in zip(inputs, rows):
            g = gold[item['id']]; selected = row['keys']
            e = {'evidence_recall': len(g & set(selected)) / len(g), 'fcr': int(g <= set(selected))}
            for k in (1, 2, 5): e[f'recall_at_{k}'] = len(g & set(selected[:k])) / len(g)
            e['coverage_at_5'] = e['recall_at_5']; e['full_support_at_5'] = int(g <= set(selected[:5])); evid.append(e)
        conditions.append({'tau': tau, 'n': len(rows), 'em': sum(x['ExactMatch'] for x in em) / len(rows),
            'f1': sum(x['F1'] for x in f1) / len(rows), 'evidence': {k: sum(e[k] for e in evid) / len(rows) for k in evid[0]},
            'context_delete_rate': 1 - sum(r['post_count'] for r in rows) / (20 * len(rows)),
            'avg_context': sum(r['post_count'] for r in rows) / len(rows), 'actual_qa_calls': sum(r['qa_calls'] for r in rows),
            'reuse': sum(r['qa_calls'] == 0 for r in rows),
            'format_recoveries': sum(bool(r.get('format_recovery')) for r in rows),
            'tokens': {k: sum(r['raw_response']['usage'].get(k, 0) + (r.get('format_recovery') or {}).get('recovery_response',{}).get('usage',{}).get(k,0) for r in rows) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens')},
            'fallback': sum(r['fallback'] for r in rows), 'protocol': {'completed': len(rows), 'requested': a.limit, 'failed': 0, 'duplicates': 0},
            'per_item': [{'id': i['id'], 'em': e['ExactMatch'], 'f1': f['F1']} for i, e, f in zip(inputs, em, f1)]})
    summary = {'status': 'completed', 'dataset': a.dataset, 'family': a.model_family, 'conditions': conditions,
               'formal_threshold_unchanged': spec['threshold'], 'no_threshold_selection': True, 'fingerprint': fp}
    dest = folder / f'summary-{a.limit}.json'
    if dest.exists(): raise FileExistsError('Preserve previous summary')
    atomic(dest, summary)
    with (ROOT / 'docs/rag-experiment-metrics-register.md').open('a') as f:
        f.write(f'\n- {datetime.now(timezone.utc).isoformat()} SEF Native20 descriptive sensitivity {a.dataset}/{a.model_family} smoke-{a.limit}: '
                f'{a.limit}x4 conditions; summary `{dest}`; frozen formal tau{spec["threshold"]}; no DCD/no threshold promotion; Gold offline.\n')
    print(json.dumps([{k: v for k, v in c.items() if k != 'per_item'} for c in conditions], indent=2))


if __name__ == '__main__': main()
