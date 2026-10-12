#!/usr/bin/env python3
"""Isolated Gold-blind fixed-K and SEF-count-matched QA replay. Plan by default."""
import argparse
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import requests
import yaml

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[2]
# Historical result ownership stays unchanged across source-only migration.
OWNER = ROOT / 'experiment/sef-budget-controls'
sys.path.insert(0, str(ROOT / 'experiment/experiment_script/dcfrag'))
from qa_answer_protocol import extract_final_answer

SYSTEM = ('Answer the question using the supplied context. Return only Answer: followed by a concise answer. '
          'Do not provide reasoning, analysis, explanations, or a thinking trace.')
MODES = ('top5', 'top10', 'matched', 'sef', 'all')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def atomic(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    tmp.replace(path)


def owned_output(path, sources):
    path = path.resolve()
    if not path.is_relative_to((OWNER / 'results').resolve()):
        raise ValueError('Output must be inside this experiment/results/')
    for source in sources:
        source = source.resolve()
        if path == source or path.is_relative_to(source) or source.is_relative_to(path):
            raise ValueError('Output overlaps read-only source')
    return path


def choose(source, sef, mode):
    pool = source['merged_passage_keys']
    if not pool or len(pool) != len(set(pool)):
        raise ValueError('Empty/duplicate candidate pool')
    if sef is not None:
        if source['query_id'] != sef['query_id'] or source['question'] != sef['question'] or pool != sef['merged_passage_keys']:
            raise ValueError('SEF/source snapshot mismatch')
        if not sef.get('config', {}).get('sef_enabled') or bool(sef['config'].get('dcd_enabled')) != bool(source['config'].get('dcd_enabled')):
            raise ValueError('Expected same-family SEF-enabled reference')
        scores = sef['sef_scores']
        if [s['passage_key'] for s in scores] != pool:
            raise ValueError('Incomplete or reordered SEF scores')
        expected = [s['passage_key'] for s in scores if s['label'] == 1]
        if not expected:
            if not sef.get('sef_empty_context_fallback'):
                raise ValueError('Unexplained empty selection')
            expected = [max(scores, key=lambda s: s['probability'])['passage_key']]
        if sef['final_context_passage_keys'] != expected:
            raise ValueError('SEF reference final selection inconsistent with labels/fallback')
    if mode in ('matched', 'sef'):
        if sef is None:
            raise ValueError('SEF reference required')
        selected = sef['final_context_passage_keys']
        return pool[:len(selected)] if mode == 'matched' else selected
    if mode == 'all':
        return list(pool)
    k = int(mode.removeprefix('top'))
    if len(pool) < k:
        raise ValueError('Insufficient pool for exact fixed-K')
    return pool[:k]


def prepare(source_dir, sef_dir, dataset, family, mode, limit):
    contract = json.loads((source_dir / 'run-contract.json').read_text())
    if contract['dataset'] != dataset or contract['limit'] < limit:
        raise ValueError('Source dataset/size mismatch')
    canonical = [json.loads(l) for l in Path(contract['runtime_input']).read_text().splitlines() if l.strip()][:limit]
    if len(canonical) != limit or len({x['id'] for x in canonical}) != limit:
        raise ValueError('Canonical input count/IDs invalid')
    if any(set(x) - {'id', 'question', 'contexts'} for x in canonical):
        raise ValueError('Runtime input contains fields outside Gold-blind schema')
    # Existing sealed runtime includes non-Gold corpus contexts. Ignore them;
    # use only id/question plus candidate text from the read-only source index.
    canonical = [{'id': x['id'], 'question': x['question']} for x in canonical]
    if sef_dir:
        sc = json.loads((sef_dir / 'run-contract.json').read_text())
        if any(sc[k] != contract[k] for k in ('dataset', 'index_fingerprint', 'runtime_input')) or sc['limit'] < limit:
            raise ValueError('SEF reference contract mismatch')
    prepared = []
    for item in canonical:
        qid = item['id']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', qid):
            raise ValueError('Unsafe query ID')
        source = json.loads((source_dir / 'results' / f'{qid}.json').read_text())
        sef = json.loads((sef_dir / 'results' / f'{qid}.json').read_text()) if sef_dir else None
        for row in (source, sef):
            if row is not None and (row['status'] != 'completed' or row['query_id'] != qid or row['question'] != item['question']):
                raise ValueError('Invalid successful source item')
        if source['config']['sef_enabled'] or bool(source['config']['dcd_enabled']) != (family == 'dcd'):
            raise ValueError('Wrong source family or already filtered source')
        if family == 'native' and source['merged_passage_keys'] != source['candidate_passage_keys'][:len(source['merged_passage_keys'])]:
            raise ValueError('Native pool is not original HippoRAG ranking prefix')
        keys = choose(source, sef, mode)
        prepared.append({'query_id': qid, 'question': item['question'], 'pool': source['merged_passage_keys'], 'selected': keys,
                         'reference_selected': sef['final_context_passage_keys'] if sef else None,
                         'reference_config': sef['config'] if sef else None})
    return prepared, contract


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', choices=('hotpotqa', 'two_wiki', 'musique'), required=True)
    p.add_argument('--family', choices=('native', 'dcd'), required=True)
    p.add_argument('--mode', choices=MODES, required=True)
    p.add_argument('--source-dir', type=Path, required=True)
    p.add_argument('--sef-dir', type=Path)
    p.add_argument('--config', type=Path, required=True)
    p.add_argument('--limit', type=int, choices=(1, 10, 100, 1000), default=1)
    p.add_argument('--workers', type=int, default=5)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--reuse-dir', type=Path, help='Read-only compatible smoke prefix; successful items reused without QA')
    p.add_argument('--execute', action='store_true')
    a = p.parse_args()
    if a.workers < 1: raise ValueError('Invalid workers')
    output = owned_output(a.output, [a.source_dir] + ([a.sef_dir] if a.sef_dir else []))
    inputs, source_contract = prepare(a.source_dir, a.sef_dir, a.dataset, a.family, a.mode, a.limit)
    gen = yaml.safe_load(a.config.read_text())['model']['generate_llm']
    if urlparse(gen['api_base']).hostname not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('This runner only permits local loopback endpoints')
    extra = gen.get('extra_body', {})
    if extra.get('enable_thinking') is not False or extra.get('chat_template_kwargs', {}).get('enable_thinking') is not False:
        raise ValueError('Both thinking controls must explicitly be false')
    # Text-only metadata loading, no vectors, index instance or local model.
    import pyarrow.parquet as pq
    needed = {k for row in inputs for k in row['pool']}
    contexts = {}
    for shard in sorted((Path(source_contract['index_root']) / 'chunk_embeddings').glob('*.parquet')):
        for row in pq.read_table(shard, columns=['hash_id', 'content']).to_pylist():
            if row['hash_id'] in needed: contexts[row['hash_id']] = row['content']
    if needed != set(contexts): raise ValueError('Missing exact indexed text')
    identity = {'version': 1, 'dataset': a.dataset, 'family': a.family, 'mode': a.mode, 'limit': a.limit,
                'inputs': inputs, 'text_sha256': digest(contexts), 'generation': gen, 'system_prompt': SYSTEM,
                'index_fingerprint': source_contract['index_fingerprint'],
                'runner_sha256': 'd3fb3b19bc0d568b3f40de2c4ab9a3c7a86bfb3e5cdeebd2543cabffa234d7f9', # frozen pre-migration semantic version
                'parser_sha256': hashlib.sha256((ROOT/'experiment/experiment_script/dcfrag/qa_answer_protocol.py').read_bytes()).hexdigest(),
                'source_snapshot': str(a.source_dir.resolve()),
                'sef_snapshot': str(a.sef_dir.resolve()) if a.sef_dir else None}
    fingerprint = digest(identity)
    pending = []
    for row in inputs:
        path = output / 'results' / f'{row["query_id"]}.json'
        if path.exists():
            old = json.loads(path.read_text())
            if old.get('fingerprint') != fingerprint or old.get('query_id') != row['query_id'] or old.get('status') != 'completed':
                raise ValueError('Invalid/incompatible item; preserve it and choose new output')
        else: pending.append(row)
    if (output/'run-contract.json').exists() and json.loads((output/'run-contract.json').read_text())['fingerprint'] != fingerprint:
        raise ValueError('Incompatible output contract')
    reusable = []
    if a.reuse_dir:
        old_identity = json.loads((a.reuse_dir/'identity.json').read_text())
        # Limit and source directory may differ between closed smoke and full snapshots;
        # actual index, candidate/question order, selected text and generation must match.
        for key in ('dataset', 'family', 'mode', 'generation', 'system_prompt', 'index_fingerprint', 'parser_sha256'):
            if old_identity[key] != identity[key]: raise ValueError(f'Incompatible reuse {key}')
        if old_identity['limit'] > a.limit or old_identity['inputs'] != identity['inputs'][:old_identity['limit']]:
            raise ValueError('Incompatible canonical smoke prefix')
        prefix_keys = {k for row in old_identity['inputs'] for k in row['pool']}
        if digest({k: contexts[k] for k in prefix_keys}) != old_identity['text_sha256']:
            raise ValueError('Reused prefix text mismatch')
        needed_pending = {r['query_id'] for r in pending}
        old_contract = json.loads((a.reuse_dir/'run-contract.json').read_text())
        for item in old_identity['inputs']:
            path = a.reuse_dir/'results'/f'{item["query_id"]}.json'
            if path.exists() and item['query_id'] in needed_pending:
                previous = json.loads(path.read_text())
                if previous.get('status') != 'completed' or previous.get('fingerprint') != old_contract['fingerprint'] or previous.get('query_id') != item['query_id']:
                    raise ValueError('Invalid prefix success')
                reusable.append(previous)
        reused_ids = {r['query_id'] for r in reusable}
        pending = [r for r in pending if r['query_id'] not in reused_ids]
    print(json.dumps({'requested': a.limit, 'reused': a.limit-len(pending), 'new_qa_calls': len(pending), 'new_sef_calls': 0,
                      'output': str(output), 'family': a.family, 'mode': a.mode, 'count_from_sef': a.mode == 'matched',
                      'cost_scope': 'QA replay only; inherited retrieval/SEF costs excluded, never claim zero upstream cost'}, indent=2))
    if not a.execute: return
    # Verify advertised local model before any generation, never follow redirects.
    response = requests.get(gen['api_base'].rstrip('/')+'/models', timeout=10, allow_redirects=False)
    response.raise_for_status()
    if gen['chat_model'] not in [x['id'] for x in response.json()['data']]: raise ValueError('Live model identity mismatch')
    for folder in ('results', 'failed'): (output/folder).mkdir(parents=True, exist_ok=True)
    atomic(output/'identity.json', identity)
    atomic(output/'run-contract.json', {**source_contract, 'limit': a.limit, 'fingerprint': fingerprint, 'workers': a.workers,
           'source_snapshot': str(a.source_dir.resolve()), 'sef_reference': str(a.sef_dir.resolve()) if a.sef_dir else None,
           'runtime_gold_access': 'none', 'cost_scope': 'budget_control_qa_replay', 'model_revision': 'unverified; /models checks name only'})
    atomic(output/'generation-config.json', gen)
    for previous in reusable:
        qid = previous['query_id']
        source_item = next(r for r in inputs if r['query_id'] == qid)
        # Verify selected prompt text identity from the previously saved raw request
        # identity through the same immutable sealed index (no corpus substitution).
        previous.update({'fingerprint': fingerprint, 'reused_from': str(a.reuse_dir.resolve()),
                         'reused_original_fingerprint': old_contract['fingerprint']})
        if previous['final_context_passage_keys'] != source_item['selected']:
            raise ValueError('Reused final context mismatch')
        atomic(output/'results'/f'{qid}.json', previous)
    def one(row):
        qid = row['query_id'];start = time.perf_counter()
        try:
            texts = [contexts[k] for k in row['selected']]
            prompt = ''.join(f'Wikipedia Title: {t}\n\n' for t in texts)+f'Question: {row["question"]}\nAnswer: '
            payload = {'model': gen['chat_model'], 'temperature': gen['temperature'], 'max_tokens': gen['max_tokens'], **extra,
                       'messages': [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': prompt}]}
            resp = requests.post(gen['api_base'].rstrip('/')+'/chat/completions', json=payload, timeout=600, allow_redirects=False)
            resp.raise_for_status();body = resp.json();choice = body['choices'][0]
            meta = {**body.get('usage', {}), 'finish_reason': choice['finish_reason']}
            answer, protocol = extract_final_answer(choice['message']['content'], meta)
            result = {'query_id': qid, 'question': row['question'], 'status': 'completed', 'fingerprint': fingerprint,
                      'answer': answer, 'raw_response': body, 'control_family': a.family, 'control_mode': a.mode,
                      'config': {'dcd_enabled': a.family == 'dcd', 'sef_enabled': a.mode == 'sef'},
                      'candidate_passage_keys': row['pool'], 'merged_passage_keys': row['pool'],
                      'final_context_passage_keys': row['selected'], 'context_count': len(texts),
                      'pre_filter_context_count': len(row['pool']), 'post_filter_context_count': len(texts),
                      'filtered_context_count': len(row['pool'])-len(texts), 'context_characters': sum(map(len, texts)),
                      'estimated_context_tokens': sum(map(len, texts))//4, 'count_budget_requires_sef': a.mode == 'matched',
                      'qa': {'metadata': meta, 'answer_protocol': protocol, 'cache_hit': False},
                      'cost': {'qa_calls': 1, 'dense_reranker_calls': 0}, 'cost_scope': 'budget_control_qa_replay',
                      'runtime': {'total_seconds': time.perf_counter()-start, 'qa_seconds': time.perf_counter()-start}}
            atomic(output/'results'/f'{qid}.json', result)
            (output/'failed'/f'{qid}.json').unlink(missing_ok=True)
        except Exception as e:
            atomic(output/'failed'/f'{qid}.json', {'query_id': qid, 'status': 'failed', 'error': repr(e), 'attempted_qa_calls_max': 1})
    # Bound submissions, not just active threads.
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for i in range(0, len(pending), a.workers): list(pool.map(one, pending[i:i+a.workers]))
    completed = sum((output/'results'/f'{r["query_id"]}.json').exists() for r in inputs)
    atomic(output/'reconciliation.json', {'requested': a.limit, 'completed': completed, 'failed': a.limit-completed})
    if completed == a.limit: atomic(output/'closed.json', {'status': 'closed', 'items': completed})
    else: raise SystemExit('Incomplete run; resume same command to retry missing items')


if __name__ == '__main__': main()
