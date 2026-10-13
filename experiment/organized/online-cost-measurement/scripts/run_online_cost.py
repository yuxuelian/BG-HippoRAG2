#!/usr/bin/env python3
"""Online cost measurement; one dataset/index, bounded query workers, no Gold."""
import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid

import numpy as np
import requests
from hipporag import HippoRAG
from hipporag.rerank import DSPyFilter
from runner_support import resolve_paths, parse_sealed_index_config, index_fingerprint
from qa_answer_protocol import extract_final_answer

OWNER = Path(__file__).resolve().parents[1]
ROOT = OWNER.parents[2]
SYSTEM = 'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def atomic(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=lambda x: x.tolist() if hasattr(x, 'tolist') else x.item()) + '\n')
    tmp.replace(p)


def get_json(url):
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    return r.json()


class RequestLedger:
    """Fsync request-start before sending, fsync response/error afterwards."""
    def __init__(self, path, lock):
        self.path, self.lock = path, lock

    def event(self, payload):
        with self.lock:
            with self.path.open('a') as f:
                f.write(json.dumps(payload, ensure_ascii=False) + '\n')
                f.flush()
                os.fsync(f.fileno())

    def post(self, component, url, payload, timeout):
        rid = uuid.uuid4().hex
        self.event({'request_id': rid, 'state': 'started', 'component': component,
                    'payload_sha256': hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
                    'timestamp': datetime.now(timezone.utc).isoformat()})
        try:
            r = requests.post(url, json=payload, timeout=timeout)
            self.event({'request_id': rid, 'state': 'responded', 'component': component,
                        'http_status': r.status_code, 'response': r.text})
            return r
        except Exception as exc:
            self.event({'request_id': rid, 'state': 'error', 'component': component, 'error': repr(exc)})
            raise


class Client:
    def __init__(self, model, url, usage, ledger):
        self.model, self.url, self.usage, self.ledger = model, url, usage, ledger

    def infer(self, messages, max_new_tokens=2000, **kwargs):
        payload = {'model': self.model, 'messages': messages, 'temperature': 0, 'max_tokens': max_new_tokens,
                   'enable_thinking': False, 'chat_template_kwargs': {'enable_thinking': False}}
        started = time.perf_counter()
        # No automatic retries: each failed attempt remains explicitly accounted.
        r = self.ledger.post('recognition' if max_new_tokens == 512 else 'qa', self.url + '/chat/completions', payload, 180)
        record = {'component': 'recognition' if max_new_tokens == 512 else 'qa',
                  'seconds': time.perf_counter() - started, 'http_status': r.status_code}
        self.usage.append(record)
        r.raise_for_status()
        body = r.json()
        choice = body['choices'][0]
        meta = {**body.get('usage', {}), 'finish_reason': choice['finish_reason']}
        record['metadata'] = meta
        record['response_text'] = choice['message']['content']
        if choice['finish_reason'] != 'stop':
            raise ValueError('Non-normal LLM finish: ' + str(choice['finish_reason']))
        return choice['message']['content'], meta, False


class StructuralFilter(DSPyFilter):
    """Repair only a mismatched ')' where JSON array stack requires ']'."""
    def parse_filter(self, response):
        facts, status = super().parse_filter(response)
        self.structural_repairs = 0
        if status != 'parse_error' or not isinstance(response, str):
            return facts, status
        stack, quoted, escape, output = [], False, False, []
        for char in response:
            if quoted:
                output.append(char)
                if escape:
                    escape = False
                elif char == '\\\\':
                    escape = True
                elif char == '"':
                    quoted = False
                continue
            if char == '"':
                quoted = True
            elif char in '[{':
                stack.append(char)
            elif char == ')' and stack and stack[-1] == '[':
                char = ']'
                self.structural_repairs += 1
                stack.pop()
            elif char in ']}':
                if not stack or stack[-1] != {']': '[', '}': '{'}[char]:
                    return facts, status
                stack.pop()
            output.append(char)
        if not self.structural_repairs:
            return facts, status
        repaired, repaired_status = super().parse_filter(''.join(output))
        return repaired, repaired_status


class LocalFilter:
    """Only DSPy prompt/usage state is worker-local; the index is never copied."""
    def __init__(self, rag, local):
        self.rag, self.local = rag, local

    def __call__(self, *args, **kwargs):
        f = StructuralFilter(self.rag)
        f.llm_infer_fn = self.local.client.infer
        result = f(*args, **kwargs)
        if result[2].get('parse_status') not in ('valid_nonempty', 'valid_empty'):
            # Exactly one retry of the unchanged request; failed usage/time retained.
            result = f(*args, **kwargs)
            result[2]['recognition_retried'] = True
        result[2]['structural_repairs'] = getattr(f, 'structural_repairs', 0)
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dataset', choices=('hotpotqa', 'two_wiki', 'musique'), required=True)
    ap.add_argument('--arm', choices=('native-top5', 'native-top20', 'dcd-all', 'dcd-sef'), required=True)
    ap.add_argument('--limit', type=int, choices=(1, 10, 100, 1000), required=True)
    ap.add_argument('--workers', type=int, default=5)
    ap.add_argument('--run-id', default='measurement-01')
    ap.add_argument('--preflight-only', action='store_true')
    ap.add_argument('--reuse-prefix-dir', type=Path, help='Reuse audited warm-ledger prefix after strict protocol/source comparison')
    a = ap.parse_args()
    if a.workers < 1 or not all(x.isalnum() or x in '-_' for x in a.run_id):
        raise ValueError('Invalid workers/run ID')
    cfg_path = OWNER / 'configs/protocol.json'
    protocol = json.loads(cfg_path.read_text())
    paths = resolve_paths(a.dataset)
    raw = [json.loads(l) for l in paths['queries'].read_text().splitlines() if l.strip()]
    if any(set(r) - {'id', 'question', 'contexts'} or not {'id', 'question'} <= set(r) for r in raw):
        raise ValueError('Unexpected runtime fields; no Gold permitted')
    # contexts is the existing non-Gold corpus projection; never pass it to runtime.
    items = [{'id': r['id'], 'question': r['question']} for r in raw[:a.limit]]
    if len(items) != a.limit or len({x['id'] for x in items}) != a.limit:
        raise ValueError('Canonical accounting mismatch')
    if any('/' in x['id'] or '..' in x['id'] for x in items):
        raise ValueError('Unsafe query ID')
    out = OWNER / 'results' / a.run_id / a.arm / a.dataset
    out = out.resolve()
    if OWNER not in out.parents:
        raise ValueError('Output ownership violation')
    services = {}
    for name in ('qa', 'embedding', 'reranker'):
        services[name] = get_json(protocol[name]['endpoint'] + '/models')
        if protocol[name]['model'] not in [x['id'] for x in services[name]['data']]:
            raise ValueError('Live model mismatch: ' + name)
    if a.arm == 'dcd-sef':
        services['sef'] = get_json(protocol['sef']['endpoint'] + '/status')
        if services['sef']['checkpoint'] != protocol['sef']['checkpoint']:
            raise ValueError('SEF checkpoint mismatch')
    contract = {'dataset': a.dataset, 'arm': a.arm, 'runtime_input': str(paths['queries']),
                'runtime_sha256': sha(paths['queries']), 'index_fingerprint': index_fingerprint(paths),
                'protocol': protocol, 'script_sha256': sha(Path(__file__)),
                'runtime_gold_access': 'none', 'index_instances': 1,
                'cache_policy': 'no QA/recognition application cache; embedding of each query measured online',
                'cost_scope': 'online end-to-end excluding index/model initialization, includes HTTP queues',
                'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()}
    fp = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
    contract['fingerprint'] = fp
    old_path = out / 'contract.json'
    if old_path.exists() and json.loads(old_path.read_text()) != contract:
        raise ValueError('Existing run contract differs; preserve old output')
    if not old_path.exists():
        atomic(old_path, contract)
    preflight = {'contract': contract, 'services': services, 'limit': a.limit, 'workers': a.workers,
                 'ordered_ids_sha256': hashlib.sha256('\n'.join(r['id'] for r in items).encode()).hexdigest(),
                 'timestamp': datetime.now(timezone.utc).isoformat()}
    atomic(out / f'preflight-{a.limit}.json', preflight)
    if a.preflight_only:
        print(json.dumps({'preflight': 'passed', 'output': str(out), 'limit': a.limit}))
        return
    if a.reuse_prefix_dir:
        source = a.reuse_prefix_dir.resolve()
        if source == out or OWNER not in source.parents:
            raise ValueError('Prefix must be a different owned read-only run')
        before = json.loads((source / 'contract.json').read_text())
        for key in ('dataset', 'arm', 'runtime_sha256', 'index_fingerprint', 'protocol', 'cost_scope', 'cache_policy'):
            if before[key] != contract[key]:
                raise ValueError('Prefix contract mismatch: ' + key)
        # Prior measurement code is identical except new prefix recovery/commit provenance.
        audited_hashes = {hashlib.sha256(subprocess.check_output(['git', 'show',
            commit + ':experiment/organized/online-cost-measurement/scripts/run_online_cost.py'], cwd=ROOT)).hexdigest()
            for commit in ('9041d23', 'a63cff9')}
        if before['script_sha256'] not in audited_hashes:
            raise ValueError('Prefix did not use audited frozen measurement script')
        gate_path = source / 'metrics-100.json'
        gate = json.loads(gate_path.read_text())
        if gate['n'] != 100 or gate['protocol']['failed'] or gate['protocol']['duplicates']:
            raise ValueError('Require complete audited 100-question prefix')
        prefix_rows = []
        for item in items:
            path = source / 'items' / f'{item["id"]}.json'
            if not path.exists():
                break
            row = json.loads(path.read_text())
            if row.get('status') != 'success' or row.get('fingerprint') != before['fingerprint'] or row['question'] != item['question']:
                raise ValueError('Invalid prefix item')
            target = out / 'items' / path.name
            if not target.exists():
                row['source_prefix'] = str(path)
                row['source_fingerprint'] = row['fingerprint']
                row['fingerprint'] = fp
                atomic(target, row)
            prefix_rows.append(item['id'])
        if len(prefix_rows) != 100 or a.limit != 1000:
            raise ValueError('Full continuation requires exactly 100 audited prefix items')
        if not (out / 'prefix-reuse.json').exists():
            # Copy request/warmup ledgers without changing the source; IDs remain auditable.
            for filename in ('requests.jsonl', 'warmup-requests.jsonl'):
                if (out / filename).exists():
                    raise ValueError('Existing ledger without reuse manifest')
                (out / filename).write_bytes((source / filename).read_bytes())
            atomic(out / 'prefix-reuse.json', {'source': str(source), 'query_ids': prefix_rows,
                   'source_contract_sha256': sha(source / 'contract.json'), 'source_script_sha256': before['script_sha256'],
                   'policy': 'same frozen runtime semantics; only prefix recovery added, no model/index/prompt changes'})
    pending = []
    for item in items:
        p = out / 'items' / f'{item["id"]}.json'
        if p.exists():
            row = json.loads(p.read_text())
            if row.get('status') != 'success' or row.get('fingerprint') != fp or row.get('query_id') != item['id']:
                raise ValueError('Incompatible existing success file')
        else:
            pending.append(item)
    if not pending:
        print('All requested items already complete; no new calls')
        return
    available_kb = int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))
    if available_kb < 3 * 1024 * 1024:
        raise MemoryError('Less than 3 GiB available before dataset index load')
    cfg = parse_sealed_index_config(paths, a.dataset, out / 'unused-index-cache')
    cfg.reranker_base_url = protocol['reranker']['endpoint']
    cfg.reranker_model_name = protocol['reranker']['model']
    local = threading.local()
    failed = []
    ledger_lock = threading.Lock()
    warmup = []
    warm_client = Client(protocol['qa']['model'], protocol['qa']['endpoint'], warmup,
                         RequestLedger(out / 'warmup-requests.jsonl', ledger_lock))
    warm_client.infer([{'role': 'user', 'content': 'Return only: Ready.'}])
    if a.arm == 'dcd-sef':
        r = warm_client.ledger.post('sef_warmup', protocol['sef']['endpoint'] + '/score',
            {'candidate_id': 'warmup-' + uuid.uuid4().hex,
             'input_text': '<question>What is a planet?</question><context>A planet orbits a star.</context>',
             'timeout_seconds': 90}, 95)
        r.raise_for_status()
        atomic(out / ('warmup-sef-' + uuid.uuid4().hex + '.json'), r.json())
    atomic(out / ('warmup-qa-' + uuid.uuid4().hex + '.json'), warmup)
    start_wall = time.perf_counter()
    with HippoRAG(global_config=cfg) as rag:
        if not rag.ready_to_retrieve:
            rag.prepare_retrieval_objects()
        rag.rerank_filter = LocalFilter(rag, local)
        # Initialization and model loading are explicitly excluded, no QA query is precomputed.
        def one(item):
            usage = []
            ledger = RequestLedger(out / 'requests.jsonl', ledger_lock)
            local.client = Client(protocol['qa']['model'], protocol['qa']['endpoint'], usage, ledger)
            started = time.perf_counter()
            times = {'retrieval_seconds': 0., 'dense_rerank_seconds': 0., 'sef_seconds': 0., 'qa_seconds': 0.}
            try:
                tick = time.perf_counter()
                rag.get_query_embeddings([item['question']])
                scores = rag.get_fact_scores(item['question'])
                fact_indices, facts, log = rag.rerank_facts(item['question'], scores)
                parse_status = log.get('parse_status', 'unknown')
                if parse_status not in ('valid_nonempty', 'valid_empty'):
                    raise ValueError('Recognition protocol failure: ' + parse_status)
                if facts:
                    ids, _ = rag.graph_search_with_fact_entities(query=item['question'], link_top_k=cfg.linking_top_k,
                              query_fact_scores=scores, top_k_facts=facts, top_k_fact_indices=fact_indices,
                              passage_node_weight=cfg.passage_node_weight)
                else:
                    ids, _ = rag.dense_passage_retrieval(item['question'])
                native = [rag.passage_node_keys[int(i)] for i in ids[:20]]
                merged = native[:5] if a.arm == 'native-top5' else list(native)
                if a.arm.startswith('dcd'):
                    dense_ids, _ = rag.dense_passage_retrieval(item['question'])
                    dense = [rag.passage_node_keys[int(i)] for i in dense_ids[:30]]
                times['retrieval_seconds'] = time.perf_counter() - tick
                if a.arm.startswith('dcd'):
                    tick = time.perf_counter()
                    response = ledger.post('dense_rerank', protocol['reranker']['endpoint'] + '/rerank', {
                        'model': protocol['reranker']['model'], 'query': item['question'],
                        'documents': [rag.chunk_embedding_store.get_row(k)['content'] for k in dense], 'top_n': 10}, 60)
                    response.raise_for_status()
                    body = response.json()
                    ranked = body.get('results', body.get('data'))
                    positions = [int(r['index']) for r in ranked]
                    if len(positions) != 10 or len(set(positions)) != 10 or any(i < 0 or i >= 30 for i in positions):
                        raise ValueError('Invalid reranker result')
                    merged = list(dict.fromkeys(native[:10] + [dense[i] for i in positions]))
                    times['dense_rerank_seconds'] = time.perf_counter() - tick
                pre = list(merged)
                probabilities, fallback = [], False
                if a.arm == 'dcd-sef':
                    tick = time.perf_counter()
                    for i, key in enumerate(pre):
                        candidate_id = f'{a.dataset}:{item["id"]}:{i}:{key}'
                        r = ledger.post('sef', protocol['sef']['endpoint'] + '/score', {
                            'candidate_id': candidate_id,
                            'input_text': f'<question>{item["question"]}</question><context>{rag.chunk_embedding_store.get_row(key)["content"]}</context>',
                            'timeout_seconds': 60}, 65)
                        r.raise_for_status()
                        body = r.json()
                        if body['candidate_id'] != candidate_id or body['model_checkpoint'] != protocol['sef']['checkpoint']:
                            raise ValueError('SEF response identity mismatch')
                        if body.get('cold_start') is not False:
                            raise ValueError('SEF cold-start occurred inside measured request; preserve as diagnostic')
                        probability = float(body['probability'])
                        if not 0 <= probability <= 1:
                            raise ValueError('SEF probability invalid')
                        probabilities.append(probability)
                    merged = [k for k, p in zip(pre, probabilities) if p >= protocol['sef']['threshold']]
                    if not merged:
                        merged = [pre[int(np.argmax(probabilities))]]
                        fallback = True
                    times['sef_seconds'] = time.perf_counter() - tick
                contexts = [rag.chunk_embedding_store.get_row(k)['content'] for k in merged]
                prompt = ''.join(f'Wikipedia Title: {p}\n\n' for p in contexts) + f'Question: {item["question"]}\nAnswer: '
                tick = time.perf_counter()
                answer, metadata, _ = local.client.infer([{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': prompt}])
                answer, answer_protocol = extract_final_answer(answer, metadata)
                times['qa_seconds'] = time.perf_counter() - tick
                times['total_seconds'] = time.perf_counter() - started
                row = {'status': 'success', 'fingerprint': fp, 'query_id': item['id'], 'question': item['question'],
                       'answer': answer, 'answer_protocol': answer_protocol, 'native_passage_keys': native,
                       'merged_passage_keys': pre, 'final_context_passage_keys': merged,
                       'sef_probabilities': probabilities, 'sef_fallback': fallback,
                       'recognition_parse_status': parse_status, 'recognition_dense_fallback': not bool(facts),
                       'recognition_structural_repairs': log.get('structural_repairs', 0),
                       'runtime': times, 'llm_usage': usage, 'context_count': len(merged),
                       'context_characters': sum(map(len, contexts)), 'runtime_gold_access': 'none',
                       'request_start': started, 'request_end': time.perf_counter()}
                atomic(out / 'items' / f'{item["id"]}.json', row)
                print('success', a.dataset, a.arm, item['id'], times, flush=True)
            except Exception as exc:
                atomic(out / 'failed' / f'{item["id"]}.json', {'status': 'failed', 'query_id': item['id'],
                       'fingerprint': fp, 'error': repr(exc), 'llm_usage': usage,
                       'elapsed_seconds': time.perf_counter() - started, 'runtime_gold_access': 'none'})
                raise
        with ThreadPoolExecutor(max_workers=a.workers) as executor:
            iterator = iter(pending)
            futures = {executor.submit(one, r) for r in [next(iterator, None) for _ in range(min(a.workers, len(pending)))] if r}
            stop = False
            while futures:
                done, futures = wait(futures, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        f.result()
                    except Exception as exc:
                        failed.append(repr(exc)); stop = True
                    if not stop:
                        item = next(iterator, None)
                        if item:
                            futures.add(executor.submit(one, item))
    if failed:
        atomic(out / f'failed-gate-{a.limit}.json', {'status': 'protocol_failure', 'errors': failed})
        raise SystemExit('Protocol failure; preserved successes and diagnostics')
    if index_fingerprint(paths) != contract['index_fingerprint']:
        raise ValueError('Sealed index mutated')
    atomic(out / f'closed-{a.limit}.json', {'status': 'closed', 'limit': a.limit,
           'reused': a.limit - len(pending), 'new_completed': len(pending),
           'wall_seconds_this_invocation': time.perf_counter() - start_wall, 'workers': a.workers})


if __name__ == '__main__':
    main()
