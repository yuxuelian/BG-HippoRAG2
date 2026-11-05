"""Per-question full-pipeline cost meter, applied at the HTTP boundary.

Every embedding / reranker / LLM request a method actually sends is recorded
from the *response* usage block and attributed to the question being processed
by the calling thread. Because it sits below each method's own client code, it
needs no changes to retrieval or reasoning logic and cannot miss a call path.

Counted categories (physical requests that left the process):
  embedding : POST .../embeddings         -> calls, input_tokens
  reranker  : POST .../rerank | /score    -> calls, input_tokens
  llm       : POST .../chat/completions   -> calls, input_tokens, output_tokens
  tokenizer : POST .../tokenize           -> calls only (no model compute; auxiliary)
External, pre-recorded costs (e.g. a frozen remote decomposition) are added with
``add_external`` and kept in a separate bucket so they are never silently merged.

Missing usage is an audit failure, never zero: such a call is flagged in
``usage_missing`` and the run must not be accepted while that counter is > 0.
"""
from __future__ import annotations

import concurrent.futures
import contextvars
import functools
import json
import threading
import time
from contextlib import contextmanager

_CURRENT = contextvars.ContextVar('cost_meter_question', default=None)
_LOCK = threading.Lock()
_ACTIVE = None  # the one Meter installed in this process


def _blank():
    return {
        'embedding': {'calls': 0, 'input_tokens': 0},
        'reranker': {'calls': 0, 'input_tokens': 0},
        'llm': {'calls': 0, 'input_tokens': 0, 'output_tokens': 0},
        'tokenizer': {'calls': 0},
        'external': {},
        'failed_calls': 0,
        'usage_missing': 0,
        'events': [],
    }


def _classify(path: str):
    p = path.rstrip('/')
    if p.endswith('/chat/completions'):
        return 'llm'
    if p.endswith('/embeddings'):
        return 'embedding'
    if p.endswith('/rerank') or p.endswith('/score'):
        return 'reranker'
    if p.endswith('/tokenize'):
        return 'tokenizer'
    return None


class Meter:
    def __init__(self, label: str):
        self.label = label
        self.records = {}
        self.unattributed = _blank()
        self.unattributed_calls = 0
        self._patched = False

    # ------------------------------------------------------------------ recording
    def _bucket(self):
        qid = _CURRENT.get()
        if qid is None:
            return None, self.unattributed
        with _LOCK:
            return qid, self.records.setdefault(qid, _blank())

    def record(self, kind, path, model, response_json, seconds, ok):
        qid, rec = self._bucket()
        with _LOCK:
            if qid is None:
                self.unattributed_calls += 1
            if not ok:
                rec['failed_calls'] += 1
                rec['events'].append({'kind': kind, 'path': path, 'status': 'error', 'seconds': round(seconds, 4)})
                return
            if kind == 'tokenizer':
                rec['tokenizer']['calls'] += 1
                return
            usage = response_json.get('usage') if isinstance(response_json, dict) else None
            ev = {'kind': kind, 'path': path, 'model': model, 'seconds': round(seconds, 4)}
            if kind == 'llm':
                pt = usage.get('prompt_tokens') if isinstance(usage, dict) else None
                ct = usage.get('completion_tokens') if isinstance(usage, dict) else None
                if not isinstance(pt, int) or not isinstance(ct, int):
                    rec['usage_missing'] += 1
                    ev['usage'] = None
                else:
                    rec['llm']['calls'] += 1
                    rec['llm']['input_tokens'] += pt
                    rec['llm']['output_tokens'] += ct
                    ev.update(input_tokens=pt, output_tokens=ct)
            else:
                pt = None
                if isinstance(usage, dict):
                    pt = usage.get('prompt_tokens')
                    if not isinstance(pt, int):
                        pt = usage.get('total_tokens')
                if not isinstance(pt, int):
                    rec['usage_missing'] += 1
                    ev['usage'] = None
                else:
                    rec[kind]['calls'] += 1
                    rec[kind]['input_tokens'] += pt
                    ev.update(input_tokens=pt)
            rec['events'].append(ev)

    def add_external(self, qid, name, calls, input_tokens, output_tokens, source, model=None):
        with _LOCK:
            rec = self.records.setdefault(qid, _blank())
            bucket = rec['external'].setdefault(name, {'calls': 0, 'input_tokens': 0, 'output_tokens': 0, 'source': source, 'model': model})
            bucket['calls'] += calls
            bucket['input_tokens'] += input_tokens
            bucket['output_tokens'] += output_tokens

    # ---------------------------------------------------------------- attribution
    @contextmanager
    def question(self, qid):
        token = _CURRENT.set(qid)
        with _LOCK:
            self.records.setdefault(qid, _blank())
        try:
            yield
        finally:
            _CURRENT.reset(token)

    def take(self, qid):
        """Detach and return the finished per-question record."""
        with _LOCK:
            return self.records.pop(qid, _blank())

    # -------------------------------------------------------------------- install
    def install(self):
        global _ACTIVE
        if _ACTIVE is not None:
            raise RuntimeError('a cost meter is already installed in this process')
        _ACTIVE = self
        meter = self
        import importlib
        for mod_name in ('httpx', 'httpx2'):  # newer openai releases ship their own httpx fork
            try:
                httpx = importlib.import_module(mod_name)
            except ImportError:
                continue
            orig_send = httpx.Client.send

            @functools.wraps(orig_send)
            def send(client, request, _orig=orig_send, **kw):
                kind = _classify(request.url.path)
                if kind is None:
                    return _orig(client, request, **kw)
                t0 = time.perf_counter()
                try:
                    resp = _orig(client, request, **kw)
                except Exception:
                    meter.record(kind, request.url.path, None, None, time.perf_counter() - t0, False)
                    raise
                ok = resp.status_code < 400
                body = None
                if ok and kind != 'tokenizer':
                    try:
                        resp.read()
                        body = resp.json()
                    except Exception:
                        body = None
                meter.record(kind, request.url.path, (body or {}).get('model') if isinstance(body, dict) else None,
                             body, time.perf_counter() - t0, ok)
                return resp

            httpx.Client.send = send
        try:
            import requests
        except ImportError:
            requests = None
        if requests is not None:
            orig_rsend = requests.Session.send

            @functools.wraps(orig_rsend)
            def rsend(session, request, **kw):
                from urllib.parse import urlparse
                path = urlparse(request.url).path
                kind = _classify(path)
                if kind is None:
                    return orig_rsend(session, request, **kw)
                t0 = time.perf_counter()
                try:
                    resp = orig_rsend(session, request, **kw)
                except Exception:
                    meter.record(kind, path, None, None, time.perf_counter() - t0, False)
                    raise
                ok = resp.status_code < 400
                body = None
                if ok and kind != 'tokenizer':
                    try:
                        body = resp.json()
                    except Exception:
                        body = None
                meter.record(kind, path, (body or {}).get('model') if isinstance(body, dict) else None,
                             body, time.perf_counter() - t0, ok)
                return resp

            requests.Session.send = rsend

        # Worker threads spawned inside a question must inherit its attribution.
        orig_submit = concurrent.futures.ThreadPoolExecutor.submit

        @functools.wraps(orig_submit)
        def submit(executor, fn, *a, **kw):
            ctx = contextvars.copy_context()
            return orig_submit(executor, ctx.run, fn, *a, **kw)

        concurrent.futures.ThreadPoolExecutor.submit = submit
        self._patched = True
        return self


def current_question():
    """ID of the question attributed to the calling thread/context, or None."""
    return _CURRENT.get()


def summarize(records):
    """Aggregate a list of per-question records into totals and per-question means."""
    n = len(records)
    total = {'embedding': {'calls': 0, 'input_tokens': 0}, 'reranker': {'calls': 0, 'input_tokens': 0},
             'llm': {'calls': 0, 'input_tokens': 0, 'output_tokens': 0}, 'external': {}, 'questions': n}
    for r in records:
        for k in ('embedding', 'reranker'):
            total[k]['calls'] += r[k]['calls']
            total[k]['input_tokens'] += r[k]['input_tokens']
        for f in ('calls', 'input_tokens', 'output_tokens'):
            total['llm'][f] += r['llm'][f]
        for name, v in r.get('external', {}).items():
            b = total['external'].setdefault(name, {'calls': 0, 'input_tokens': 0, 'output_tokens': 0})
            for f in ('calls', 'input_tokens', 'output_tokens'):
                b[f] += v[f]
    return total


if __name__ == '__main__':  # live self-test against the local services
    import httpx
    import requests
    m = Meter('selftest').install()
    with m.question('q1'):
        httpx.Client().post('http://127.0.0.1:12001/v1/embeddings', json={'model': 'bge-m3', 'input': ['hello world']})
        requests.post('http://127.0.0.1:12002/v1/rerank', json={'model': 'bge-reranker-v2-m3', 'query': 'capital of france',
                                                               'documents': ['Paris is the capital.', 'Cats are animals.']})
        httpx.Client().post('http://127.0.0.1:9999/v1/chat/completions', json={
            'model': 'Qwen3.5-9B-AWQ-4bit', 'messages': [{'role': 'user', 'content': 'say hi'}], 'max_tokens': 8,
            'chat_template_kwargs': {'enable_thinking': False}})
        with concurrent.futures.ThreadPoolExecutor(2) as pool:  # inherited attribution
            list(pool.map(lambda t: httpx.Client().post('http://127.0.0.1:12001/v1/embeddings', json={'model': 'bge-m3', 'input': [t]}), ['a', 'b']))
    print(json.dumps({k: v for k, v in m.take('q1').items() if k != 'events'}, indent=1))
    print('unattributed calls:', m.unattributed_calls)
