"""Build one dataset-wide HippoRAG index and record its end-to-end build cost.

Adapted from the original index builder (``run_native_hipporag.py`` +
``seal_hipporag_index.py``), which measured only one ``HippoRAG.index`` call and
therefore could not report end-to-end construction cost. This script keeps the
same corpus construction, embedding identity and seal rules, uses a new
generation model (``Qwen3.5-9B-AWQ-4bit``) for OpenIE, and adds explicit
accounting: wall-clock phases, OpenIE LLM calls with real token usage, embedding
requests/tokens/characters, OpenIE chunk throughput, peak RSS and index size.

Resumable, small-batch construction
-----------------------------------
The expensive phase (OpenIE, two LLM calls per chunk) is executed in small
batches. Every completed batch is fsync-free but atomically published as one
``checkpoints/openie/part-XXXXXX.jsonl`` file, so a crash loses at most one
batch. On restart the parts are read back, finished chunks are skipped, and only
the missing chunks are requested. Failed chunks are retried individually with an
escalating token budget, so a single malformed/truncated sentence never forces a
restart of the whole build. The remaining phases (chunk/entity/fact embeddings,
graph construction) are also skippable: their completion is recorded in
``checkpoints/state.json`` and embedding stores are persisted in batches.

Retrieval smoke test and seal
-----------------------------
After a complete build, one Gold-blind question is retrieved against the index
through a fresh read-only ``HippoRAG`` instance. Only if the smoke test returns
five non-empty passages from the corpus does the script seal the index
(write-once ``SEALED.json`` with a per-file SHA-256 inventory). A post-seal
read-only retrieval re-check proves the sealed artifact is loadable.

Examples
--------
    # plan only, no model calls
    python 10_build_index_cost.py --dataset hotpotqa --preflight

    # resumable measured build, smoke test and seal
    python 10_build_index_cost.py --dataset hotpotqa \
        --index-root experiment/shared/02_indexs --openie-workers 10 --seal

    # resume after a crash: re-run the exact same command
    python 10_build_index_cost.py --dataset hotpotqa \
        --index-root experiment/shared/02_indexs --openie-workers 10 --seal
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import resource
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from datetime import datetime, timezone
from pathlib import Path

from string import Template
from threading import RLock

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT / 'experiment2/shared'
OUTPUT = ROOT / 'experiment2/experiment_results/index-build-cost'
PROMPT_VERSION = 'plain-openie-v1'
NER_TEMPLATE = Template('''Extract named entities from the passage. Output plain text only.
Write one entity per line as Entity: <name>. Do not use JSON or markdown.
If none, output exactly None. End with a line containing End.
Example:
Entity: Radio City
Entity: India
End
Passage:
$passage''')
TRIPLE_TEMPLATE = Template('''Extract factual subject-relation-object triples explicitly supported by the passage.
Use the entity list as hints, not as facts. Output plain text only, not JSON or markdown.
For each triple write exactly three labeled lines, in this order:
Subject: Radio City
Relation: is located in
Object: India
Repeat this three-line format for each triple. No blank values or extra lines.
If no facts, output exactly None. End with a line containing End.
Entities:
$entities
Passage:
$passage''')

DATASETS = ('hotpotqa', 'two_wiki', 'musique')
SEALED_NAME = 'SEALED.json'
CHECKPOINT_DIR = 'checkpoints'
OPENIE_PARTS = 'openie'
LEGACY_INDEX_ROOT = SHARED / '02_indexs_bak'
SKIP_SEAL_PREFIXES = ('llm_cache/', 'logs/', 'tmp/', '__pycache__/')
THINKING_OFF = {'enable_thinking': False, 'chat_template_kwargs': {'enable_thinking': False}}
JSON_OBJECT = {'type': 'json_object'}
ENTITY_TEXT_KEYS = ('text', 'entity', 'name', 'value', 'label', 'entity_text')
TRIPLE_KEY_SETS = (
    ('subject', 'predicate', 'object'),
    ('subject', 'relation', 'object'),
    ('head', 'relation', 'tail'),
    ('head', 'predicate', 'tail'),
    ('s', 'p', 'o'),
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _write_json_atomic(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('w', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False)
    os.replace(tmp, path)


atomic = _write_json_atomic


def _write_jsonl_atomic(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('w', encoding='utf-8') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


class ChunkFailure(RuntimeError):
    """One chunk still failed after every single-chunk retry."""

    def __init__(self, chunk_id: str, stage: str, cause: BaseException) -> None:
        super().__init__(f'{stage} failed for chunk {chunk_id} after all retries: {cause!r}')
        self.chunk_id = chunk_id
        self.stage = stage
        self.cause = cause


# ---------------------------------------------------------------------------
# Cost ledger (persisted after every batch so a crash never loses accounting)
# ---------------------------------------------------------------------------


def synchronized(method):
    from functools import wraps
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapped


class CostLedger:
    """Counters and timers shared by the OpenIE loop and the embedding proxies."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = RLock()
        self.call_bound = None
        self.started = time.monotonic()
        self._last_flush = self.started
        self.data = self._blank()

    @staticmethod
    def _blank() -> dict:
        return {
            'schema': 'hipporag-build-ledger-v1',
            'started_at_utc': now(),
            'updated_at_utc': now(),
            'runs': 0,
            'wall_seconds': 0.0,
            'phases': {},
            'openie': {
                'requests': 0,
                'cache_hits': 0,
                'errors': 0,
                'retries': 0,
                'prompt_tokens': 0,
                'completion_tokens': 0,
                'billable_prompt_tokens': 0,
                'billable_completion_tokens': 0,
                'active_seconds': 0.0,
                'chunks_complete': 0,
                'chunks_coerced': 0,
                'ner_truncations': 0,
                'triple_truncations': 0,
                'ner_repaired': 0,
                'triple_repaired': 0,
                'cache_bypasses': 0,
                'ner_budget_escalations': 0,
            },
            'embedding': {
                'requests': 0,
                'texts': 0,
                'chars': 0,
                'prompt_tokens': 0,
                'active_seconds': 0.0,
                'stores': {},
            },
            'rss_peak_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }

    @classmethod
    def load(cls, path: Path) -> 'CostLedger':
        ledger = cls(path)
        if path.is_file():
            stored = json.loads(path.read_text(encoding='utf-8'))
            if stored.get('schema') != 'hipporag-build-ledger-v1':
                raise SystemExit(f'unknown ledger schema in {path}')
            blank = cls._blank()
            for key, value in blank.items():
                if key not in stored:
                    stored[key] = value
                elif isinstance(value, dict):
                    for sub_key, sub_value in value.items():
                        stored[key].setdefault(sub_key, sub_value)
            ledger.data = stored
            ledger.data['started_at_utc'] = stored.get('started_at_utc') or now()
        ledger.data['runs'] = int(ledger.data.get('runs', 0)) + 1
        ledger._last_flush = time.monotonic()
        return ledger

    # -- accounting -------------------------------------------------------
    def phase(self, name: str, seconds: float) -> None:
        phases = self.data['phases']
        phases[name] = round(float(phases.get(name, 0.0)) + seconds, 6)

    @synchronized
    def openie_call(self, seconds: float, metadata: dict | None, cache_hit: bool, stage: str) -> None:
        openie = self.data['openie']
        metadata = metadata or {}
        prompt = metadata.get('prompt_tokens')
        completion = metadata.get('completion_tokens')
        if not isinstance(prompt, int) or not isinstance(completion, int) or prompt < 0 or completion < 0:
            openie['errors'] += 1
            raise RuntimeError('OpenIE response omitted usable token usage; build cost cannot be audited')
        openie['requests'] += 1
        openie['active_seconds'] = round(openie['active_seconds'] + seconds, 6)
        openie['prompt_tokens'] += prompt
        openie['completion_tokens'] += completion
        if cache_hit:
            openie['cache_hits'] += 1
        else:
            openie['billable_prompt_tokens'] += prompt
            openie['billable_completion_tokens'] += completion
        if metadata.get('finish_reason') == 'length':
            openie[f'{stage}_truncations'] += 1

    @synchronized
    def openie_error(self, seconds: float) -> None:
        self.data['openie']['errors'] += 1
        self.data['openie']['active_seconds'] = round(self.data['openie']['active_seconds'] + seconds, 6)

    @synchronized
    def openie_retry(self) -> None:
        self.data['openie']['retries'] += 1

    @synchronized
    def chunk_escalated(self) -> None:
        self.data['openie']['ner_budget_escalations'] += 1

    @synchronized
    def chunk_completed(self, coerced: int) -> None:
        self.data['openie']['chunks_complete'] += 1
        if coerced:
            self.data['openie']['chunks_coerced'] += 1

    def embedding(self, store: str, seconds: float, texts: int, chars: int, tokens: int, requests: int) -> None:
        emb = self.data['embedding']
        emb['requests'] += requests
        emb['texts'] += texts
        emb['chars'] += chars
        emb['prompt_tokens'] += tokens
        emb['active_seconds'] = round(emb['active_seconds'] + seconds, 6)
        sub = emb['stores'].setdefault(store, {'requests': 0, 'texts': 0, 'chars': 0, 'prompt_tokens': 0, 'active_seconds': 0.0})
        sub['requests'] += requests
        sub['texts'] += texts
        sub['chars'] += chars
        sub['prompt_tokens'] += tokens
        sub['active_seconds'] = round(sub['active_seconds'] + seconds, 6)

    # -- persistence ------------------------------------------------------
    @synchronized
    def flush(self) -> None:
        moment = time.monotonic()
        self.data['wall_seconds'] = round(float(self.data['wall_seconds']) + (moment - self._last_flush), 6)
        self._last_flush = moment
        self.data['updated_at_utc'] = now()
        self.data['rss_peak_kib'] = max(int(self.data.get('rss_peak_kib', 0)),
                                        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        _write_json_atomic(self.path, self.data)

    def report(self, *, dataset: str, index_dir: Path, chunks: int, corpus_sha: str,
               runtime_questions: int | None, index_bytes: int, index_files: int) -> dict:
        openie = dict(self.data['openie'])
        requests = openie['requests']
        openie['billable_requests'] = requests - openie['cache_hits']
        openie['logical_total_tokens'] = openie['prompt_tokens'] + openie['completion_tokens']
        openie['billable_total_tokens'] = openie['billable_prompt_tokens'] + openie['billable_completion_tokens']
        openie['seconds_per_chunk'] = round(openie['active_seconds'] / openie['chunks_complete'], 6) if openie['chunks_complete'] else None
        embedding = dict(self.data['embedding'])
        embedding['texts_per_second'] = round(embedding['texts'] / embedding['active_seconds'], 3) if embedding['active_seconds'] > 0 else None
        measured = openie['active_seconds'] + embedding['active_seconds']
        return {
            'schema': 'hipporag-build-cost-v2',
            'dataset': dataset,
            'built_at_utc': now(),
            'index_dir': str(index_dir),
            'corpus_sha256': corpus_sha,
            'chunks': chunks,
            'runtime_questions': runtime_questions,
            'phases_seconds': {**self.data['phases'], 'total_wall': round(float(self.data['wall_seconds']), 6)},
            'runs': self.data['runs'],
            'openie': openie,
            'embedding': embedding,
            'unattributed_seconds': round(max(0.0, float(self.data['wall_seconds']) - measured), 6),
            'resources': {
                'rss_peak_kib': int(self.data['rss_peak_kib']),
                'index_bytes': index_bytes,
                'index_files': index_files,
            },
            'token_source': 'api_usage',
            'gold_access': 'none_at_build',
        }


class CountingEmbedding:
    """Proxy for the embedding model; counts requests, texts, characters and tokens."""

    def __init__(self, inner, ledger: CostLedger, store: str) -> None:
        self._inner = inner
        self._ledger = ledger
        self._store = store

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def _account(self, texts, started):
        if isinstance(texts, str):
            texts = [texts]
        texts = list(texts)
        usage = getattr(self._inner, 'last_usage', None) or {}
        tokens = usage.get('prompt_tokens')
        tokens = tokens if isinstance(tokens, int) and tokens >= 0 else 0
        batch_size = 64
        config = getattr(self._inner, 'embedding_config', None)
        if config is not None:
            batch_size = int(config.encode_params.get('batch_size') or batch_size)
        requests = math.ceil(len(texts) / batch_size) if texts else 0
        self._ledger.embedding(self._store, time.monotonic() - started, len(texts),
                               sum(len(x) for x in texts), tokens, requests)

    def encode(self, texts, *args, **kwargs):
        started = time.monotonic()
        out = self._inner.encode(texts, *args, **kwargs)
        self._account(texts, started)
        return out

    def batch_encode(self, texts, *args, **kwargs):
        started = time.monotonic()
        out = self._inner.batch_encode(texts, *args, **kwargs)
        self._account(texts, started)
        return out


# ---------------------------------------------------------------------------
# Corpus
# ---------------------------------------------------------------------------


def read_corpus(path: Path) -> tuple[list[str], str]:
    """Read a Gold-blind corpus (one content string per line)."""
    if path.suffix == '.txt':
        companion = SHARED / '00_1000_query' / f'{path.stem}.jsonl'
        if companion.is_file():
            # TXT exports do not escape embedded newlines/colons. Verify the
            # complete TXT against an allowlisted title/text projection, then
            # use that projection solely to recover unambiguous boundaries.
            contexts = []
            groups = []
            with companion.open(encoding='utf-8') as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    view = [{'title': str(c['title']), 'text': str(c['text'])} for c in row['contexts']]
                    groups.append('\n'.join(f"{c['title']}: {c['text']}" for c in view))
                    contexts.extend(f"{c['title'].strip()}\n{c['text'].strip()}" for c in view)
            if path.read_text(encoding='utf-8') != '\n\n'.join(groups) + '\n':
                raise ValueError(f'TXT does not match title/text boundary companion: {path}')
            contents = list(dict.fromkeys(contexts))
            if not contents:
                raise ValueError(f'empty corpus: {path}')
            return contents, sha256(path)
        contents = []
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            if not line.strip():
                continue
            title, separator, text = line.partition(': ')
            if not separator or not title.strip() or not text.strip():
                raise ValueError(f'{path}:{number}: expected title: text')
            contents.append(f'{title.strip()}\n{text.strip()}')
        contents = list(dict.fromkeys(contents))
        if not contents:
            raise ValueError(f'empty corpus: {path}')
        return contents, sha256(path)
    contents = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if set(row) != {'content'}:
            raise ValueError(f'corpus rows must be content-only, found {sorted(row)}')
        contents.append(row['content'])
    if not contents:
        raise ValueError(f'empty corpus: {path}')
    if len(set(contents)) != len(contents):
        raise ValueError(f'corpus contains duplicate contents: {path}')
    return contents, sha256(path)


def project_corpus(dataset_jsonl: Path, dataset: str) -> tuple[list[str], dict]:
    """Reproduce the original projection: contexts only, dedupe by blake2b identity."""
    if dataset_jsonl.suffix != '.jsonl':
        raise ValueError('--dataset-jsonl must be a JSONL file with contexts; parquet sources must be projected first')
    seen: dict[str, str] = {}
    questions = 0
    for line in dataset_jsonl.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        questions += 1
        for context in row['contexts']:
            title = str(context['title']).strip()
            text = str(context['text']).strip()
            ident = hashlib.blake2b(f'{dataset}\0{title}\0{text}'.encode(), digest_size=16).hexdigest()
            seen.setdefault(ident, f'{title}\n{text}')
    return list(seen.values()), {'questions': questions, 'unique_documents': len(seen)}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def resolve_reference_manifest(dataset: str, index_dir: Path, explicit: Path | None) -> Path:
    if explicit is not None:
        if not explicit.is_file():
            raise SystemExit(f'reference sealed manifest does not exist: {explicit}')
        return explicit
    candidates = [index_dir / SEALED_NAME, LEGACY_INDEX_ROOT / dataset / SEALED_NAME]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit('no reference SEALED.json found; pass --reference-sealed')


def _manifest_identity(reference: Path) -> dict:
    sealed = json.loads(reference.read_text(encoding='utf-8'))
    native = sealed.get('native_index_manifest')
    candidates = [reference.parent / native] if native else []
    candidates.append(reference.parent / 'index_manifest.json')
    candidates.extend(sorted(reference.parent.glob('*/index_manifest.json')))
    manifest_path = next((path for path in candidates if path.is_file()), None)
    if manifest_path is None:
        raise SystemExit(f'reference manifest missing next to {reference}')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if 'embedding' not in manifest:
        raise SystemExit(f'reference manifest has no embedding identity: {manifest_path}')
    return manifest


def _common_config_kwargs(manifest: dict, args: argparse.Namespace, index_dir: Path, *, read_only: bool) -> dict:
    emb = manifest['embedding']
    graph = manifest.get('graph_construction', {})
    return dict(
        save_dir=str(index_dir),
        llm_name=args.openie_model,
        llm_base_url=args.openie_base_url,
        llm_api_key_env=None,
        temperature=0,
        max_new_tokens=int(args.triple_max_tokens),
        max_retry_attempts=0,
        response_format=None,
        llm_extra_body=dict(THINKING_OFF),
        embedding_model_name=emb['model_name'],
        embedding_base_url=emb['base_url'],
        embedding_provider=emb['provider'],
        embedding_return_as_normalized=bool(emb.get('normalized', True)),
        embedding_max_seq_len=int(emb.get('max_sequence_length', 2048)),
        embedding_batch_size=int(args.embedding_batch_size),
        vector_store_type=emb.get('vector_store_type', 'parquet'),
        openie_mode='online',
        openie_max_workers=int(args.openie_workers),
        openie_ner_max_tokens=int(args.ner_max_tokens),
        openie_triple_max_tokens=int(args.triple_max_tokens),
        synonymy_edge_topk=int(graph.get('synonymy_edge_topk', 2047)),
        synonymy_edge_sim_threshold=float(graph.get('synonymy_edge_sim_threshold', 0.8)),
        is_directed_graph=bool(manifest.get('is_directed_graph', False)),
        linking_top_k=5,
        retrieval_top_k=30,
        qa_top_k=5,
        llm_cache_dir=str(index_dir / 'llm_cache'),
        force_index_from_scratch=not read_only,
        force_openie_from_scratch=False,
        read_only_index=read_only,
    )


def build_config(dataset: str, index_dir: Path, args: argparse.Namespace, manifest: dict):
    from hipporag.utils.config_utils import BaseConfig
    return BaseConfig(dataset=dataset, **_common_config_kwargs(manifest, args, index_dir, read_only=False))


def smoke_config(dataset: str, index_dir: Path, args: argparse.Namespace, manifest: dict):
    from hipporag.utils.config_utils import BaseConfig
    return BaseConfig(dataset=dataset, **_common_config_kwargs(manifest, args, index_dir, read_only=True))


# ---------------------------------------------------------------------------
# OpenIE helpers (single-chunk extraction with strict parsing and retry)
# ---------------------------------------------------------------------------


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith('```'):
        body = text[3:]
        if body.startswith('json'):
            body = body[4:]
        if body.rstrip().endswith('```'):
            body = body.rstrip()[:-3]
        text = body.strip()
    return text


def _decode_payload(raw: str):
    """Decode one model response into a JSON payload, tolerating prose prefixes."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('empty model response')
    text = _strip_fences(raw)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character not in '{[':
            continue
        try:
            payload, _ = decoder.raw_decode(text[index:])
            return payload
        except json.JSONDecodeError:
            continue
    raise ValueError('response does not contain a decodable JSON payload')


def _pick_list(payload, keys: tuple[str, ...]) -> list:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        raise ValueError(f'payload must be a list or object, got {type(payload).__name__}')
    lowered = {str(key).lower(): value for key, value in payload.items()}
    for key in keys:
        if key in lowered and isinstance(lowered[key], list):
            return lowered[key]
    lists = [value for value in payload.values() if isinstance(value, list)]
    if len(lists) == 1:
        return lists[0]
    raise ValueError(f'payload has no list field among {keys}')


def _entity_strings(items: list) -> tuple[list[str], int]:
    """Coerce entity items to strings; dict entities keep their text value only."""
    out: list[str] = []
    coerced = 0
    for item in items:
        value = ''
        if isinstance(item, str):
            value = item.strip()
        elif isinstance(item, dict):
            for key in ENTITY_TEXT_KEYS:
                candidate = item.get(key)
                if isinstance(candidate, str) and candidate.strip():
                    value = candidate.strip()
                    coerced += 1
                    break
        if value:
            out.append(value)
    return list(dict.fromkeys(out)), coerced


def _triple_lists(items: list) -> tuple[list[list[str]], int]:
    """Coerce triple items to [head, relation, tail] string lists; drop malformed rows."""
    out: list[list[str]] = []
    coerced = 0
    for item in items:
        triple = None
        if isinstance(item, (list, tuple)):
            if len(item) == 3 and all(isinstance(x, str) and x.strip() for x in item):
                triple = [x.strip() for x in item]
            elif len(item) == 3 and all(x is not None and not isinstance(x, (dict, list, tuple)) for x in item):
                triple = [str(x).strip() for x in item]
                coerced += 1
        elif isinstance(item, dict):
            for keys in TRIPLE_KEY_SETS:
                values = [item.get(key) for key in keys]
                if all(isinstance(value, str) and value.strip() for value in values):
                    triple = [value.strip() for value in values]
                    coerced += 1
                    break
        if triple and all(triple):
            out.append(triple)
    unique: list[list[str]] = []
    seen = set()
    for triple in out:
        marker = tuple(triple)
        if marker not in seen:
            seen.add(marker)
            unique.append(triple)
    return unique, coerced


def _infer(rag, ledger: CostLedger, messages, max_tokens: int, stage: str, *,
           bypass_cache: bool = False, temperature: float | None = None,
           repetition_penalty: float | None = None) -> tuple[str, dict]:
    """One OpenIE request. Retries bypass the response cache so a degenerate or
    truncated cached answer can never trap a chunk in a retry loop."""
    kwargs = {'max_new_tokens': int(max_tokens)}
    response_format = getattr(getattr(rag.openie.llm_model, 'global_config', None), 'response_format', None)
    if response_format is not None:
        kwargs['response_format'] = response_format
    if bypass_cache:
        kwargs['bypass_cache'] = True
    if temperature is not None:
        kwargs['temperature'] = float(temperature)
    if repetition_penalty is not None:
        # The installed OpenAI SDK rejects unknown top-level parameters, so the
        # penalty travels inside extra_body (merged with the thinking switches).
        base_body = getattr(getattr(rag.openie.llm_model, 'global_config', None), 'llm_extra_body', None)
        extra_body = dict(base_body or THINKING_OFF)
        extra_body['repetition_penalty'] = float(repetition_penalty)
        kwargs['extra_body'] = extra_body
    started = time.monotonic()
    try:
        with ledger.lock:
            total = ledger.data['openie'].get('attempts', 0)
            if ledger.call_bound is not None and total >= ledger.call_bound:
                raise RuntimeError('OpenIE hard call bound reached')
            ledger.data['openie']['attempts'] = total + 1
        raw, metadata, cache_hit = rag.openie.llm_model.infer(messages=messages, **kwargs)
    except Exception:
        ledger.openie_error(time.monotonic() - started)
        raise
    ledger.openie_call(time.monotonic() - started, metadata, bool(cache_hit), stage)
    if bypass_cache and not cache_hit:
        ledger.data['openie']['cache_bypasses'] += 1
    return raw, (metadata or {})


def _render(rag, name: str, **kwargs):
    if name == 'ner':
        text = NER_TEMPLATE.substitute(passage=kwargs['passage'])
    else:
        text = TRIPLE_TEMPLATE.substitute(passage=kwargs['passage'], entities=kwargs['named_entity_json'])
    return [{'role': 'user', 'content': text}]


def parse_plain(raw: str, stage: str):
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if not lines or lines[-1] != 'End':
        raise ValueError('OpenIE plain-text response missing End terminator')
    lines = lines[:-1]
    if lines == ['None']:
        return {'named_entities': []} if stage == 'ner' else {'triples': []}
    if not lines:
        raise ValueError('Empty OpenIE response without None')
    if stage == 'ner':
        if any(not line.startswith('Entity: ') or not line[8:].strip() for line in lines):
            raise ValueError('Invalid Entity line')
        return {'named_entities': [line[8:].strip() for line in lines]}
    if len(lines) % 3:
        raise ValueError('Incomplete triple fields')
    triples = []
    for offset in range(0, len(lines), 3):
        values = []
        for line, label in zip(lines[offset:offset + 3], ('Subject: ', 'Relation: ', 'Object: ')):
            if not line.startswith(label) or not line[len(label):].strip():
                raise ValueError('Invalid triple field')
            values.append(line[len(label):].strip())
        triples.append(values)
    return {'triples': triples}


def _extract_with_retry(rag, ledger: CostLedger, args: argparse.Namespace, chunk_id: str, stage: str,
                        messages_fn, parse_fn, base_budget: int, token_cap: int):
    """Run one OpenIE stage for a single chunk with escalating, cache-bypassing retries.

    Attempt 0 uses the configured budget and the response cache. Later attempts bypass
    the cache (a cached degenerate answer would otherwise be returned verbatim forever)
    and add a small repetition penalty plus temperature so a repetition loop can break.
    The token budget only escalates when the previous answer was actually truncated.
    """
    budget = max(1, int(base_budget))
    last_exc: BaseException | None = None
    for attempt in range(args.chunk_retries + 1):
        raw = None
        meta: dict = {}
        temperature = None if attempt == 0 else min(0.2 * attempt, 0.9)
        penalty = None if attempt == 0 else min(1.05 + 0.05 * (attempt - 1), 1.25)
        try:
            raw, meta = _infer(rag, ledger, messages_fn(), budget, stage, bypass_cache=attempt > 0,
                               temperature=temperature, repetition_penalty=penalty)
            return parse_fn(parse_plain(raw, stage)), budget
        except Exception as exc:
            last_exc = exc
            truncated = meta.get('finish_reason') == 'length'
            if attempt >= args.chunk_retries:
                if False and truncated and isinstance(raw, str) and raw.strip():
                    # Last resort: salvage a truncated JSON payload instead of losing the chunk.
                    try:
                        from hipporag.utils.llm_utils import fix_broken_generated_json
                        salvaged = parse_fn(_decode_payload(fix_broken_generated_json(raw)))
                        ledger.data['openie'][f'{stage}_repaired'] += 1
                        return salvaged, budget
                    except Exception:
                        pass
                raise ChunkFailure(chunk_id, stage, last_exc or exc) from (last_exc or exc)
            ledger.openie_retry()
            time.sleep(min(args.retry_backoff * (2 ** attempt), 60.0))
            if truncated:
                bigger = min(budget * 2, int(token_cap))
                if bigger != budget:
                    ledger.chunk_escalated()
                    budget = bigger
    raise ChunkFailure(chunk_id, stage, last_exc)


def extract_chunk(rag, ledger: CostLedger, args: argparse.Namespace, chunk_id: str, passage: str) -> dict:
    """Run NER + triple extraction for one chunk, retrying only this chunk on failure."""
    (entities, coerced_entities), ner_budget = _extract_with_retry(
        rag, ledger, args, chunk_id, 'ner',
        lambda: _render(rag, 'ner', passage=passage),
        lambda payload: _entity_strings(_pick_list(payload, ('named_entities', 'entities'))),
        args.ner_max_tokens, args.ner_max_tokens_cap)

    (triples, coerced_triples), _ = _extract_with_retry(
        rag, ledger, args, chunk_id, 'triple',
        lambda: _render(rag, 'triple_extraction', passage=passage,
                        named_entity_json=json.dumps({'named_entities': entities})),
        lambda payload: _triple_lists(_pick_list(payload, ('triples', 'facts', 'relations'))),
        args.triple_max_tokens, args.triple_max_tokens_cap)

    ledger.chunk_completed(coerced_entities + coerced_triples)
    return {
        'idx': chunk_id,
        'passage': passage,
        'extracted_entities': entities,
        'extracted_triples': triples,
    }


# ---------------------------------------------------------------------------
# Checkpoints
# ---------------------------------------------------------------------------


def checkpoint_paths(index_dir: Path) -> dict[str, Path]:
    root = index_dir / CHECKPOINT_DIR
    return {
        'root': root,
        'openie': root / OPENIE_PARTS,
        'state': root / 'state.json',
        'ledger': root / 'cost_ledger.json',
        'failures': root / 'failed_chunks.jsonl',
        'smoke': root / 'smoke_retrieval.json',
        'sealed_smoke': root / 'sealed_retrieval_check.json',
    }


def load_state(path: Path) -> dict:
    if not path.is_file():
        return {
            'schema': 1,
            'openie_parts': 0,
            'openie_complete': False,
            'embeddings_complete': False,
            'graph_complete': False,
            'sealed': False,
        }
    state = json.loads(path.read_text(encoding='utf-8'))
    if state.get('schema') != 1:
        raise SystemExit(f'unknown checkpoint schema in {path}')
    return state


def save_state(path: Path, state: dict) -> None:
    state['updated_at_utc'] = now()
    _write_json_atomic(path, state)


def read_openie_parts(openie_dir: Path, expected: dict[str, str]) -> dict[str, dict]:
    """Load every atomically published OpenIE batch and verify it against the corpus."""
    rows: dict[str, dict] = {}
    if not openie_dir.is_dir():
        return rows
    for part in sorted(openie_dir.glob('part-*.jsonl')):
        with part.open('r', encoding='utf-8') as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                keys = set(row)
                if keys != {'idx', 'passage', 'extracted_entities', 'extracted_triples'}:
                    raise SystemExit(f'malformed checkpoint row in {part}: {sorted(keys)}')
                chunk_id = row['idx']
                if chunk_id in rows:
                    raise SystemExit(f'duplicate chunk {chunk_id} across OpenIE checkpoints')
                if chunk_id not in expected:
                    raise SystemExit(f'checkpoint chunk {chunk_id} is not in the current corpus')
                if row['passage'] != expected[chunk_id]:
                    raise SystemExit(f'checkpoint passage mismatch for {chunk_id}')
                rows[chunk_id] = row
    return rows


def write_openie_state(path: Path, rows: list[dict], provenance: dict) -> None:
    num_phrases = sum(len(row['extracted_entities']) for row in rows)
    if num_phrases:
        avg_ent_chars = round(sum(len(e) for row in rows for e in row['extracted_entities']) / num_phrases, 4)
        avg_ent_words = round(sum(len(e.split()) for row in rows for e in row['extracted_entities']) / num_phrases, 4)
    else:
        avg_ent_chars = avg_ent_words = 0
    payload = {
        'docs': rows,
        'avg_ent_chars': avg_ent_chars,
        'avg_ent_words': avg_ent_words,
        'provenance': provenance,
    }
    _write_json_atomic(path, payload)


# ---------------------------------------------------------------------------
# Build phases
# ---------------------------------------------------------------------------


def corpus_chunk_ids(contents: list[str]) -> list[str]:
    from hipporag.embedding_store import compute_mdhash_id
    return [compute_mdhash_id(content, 'chunk-') for content in contents]


def openie_phase(rag, ledger: CostLedger, args: argparse.Namespace, paths: dict[str, Path],
                 state: dict, chunk_ids: list[str], expected: dict[str, str]) -> dict[str, dict]:
    rows = read_openie_parts(paths['openie'], expected)
    if state.get('openie_complete') and len(rows) != len(chunk_ids):
        raise SystemExit(f'checkpoint says OpenIE complete but {len(rows)}/{len(chunk_ids)} rows exist')
    missing = [chunk_id for chunk_id in chunk_ids if chunk_id not in rows]
    total = len(chunk_ids)
    print(json.dumps({'phase': 'openie', 'resume': True, 'chunks': total, 'already_done': len(rows),
                      'pending': len(missing), 'batch': args.openie_batch, 'workers': args.openie_workers}),
          flush=True)

    published = [int(path.stem.split('-')[1]) for path in paths['openie'].glob('part-*.jsonl')
                 if path.stem.split('-')[1].isdigit()]
    seq = max([int(state.get('openie_parts', 0)), *published])
    processed = 0
    with ThreadPoolExecutor(max_workers=args.openie_workers) as pool:
        for start in range(0, len(missing), args.openie_batch):
            if args.max_openie_batches and processed >= args.max_openie_batches * args.openie_batch:
                print(json.dumps({'phase': 'openie', 'stopped_by_limit': True, 'done': len(rows)}), flush=True)
                break
            batch_ids = missing[start:start + args.openie_batch]
            started = time.monotonic()
            futures = {pool.submit(extract_chunk, rag, ledger, args, chunk_id, expected[chunk_id]): chunk_id
                       for chunk_id in batch_ids}
            results: list[dict] = []
            try:
                for future in as_completed(futures):
                    results.append(future.result())
            except ChunkFailure as failure:
                # Persist every chunk of this batch that did finish, so a single bad
                # sentence never discards the batch's completed work.
                for pending in futures:
                    pending.cancel()
                finished, _ = wait(list(futures), timeout=60)
                for future in finished:
                    if future.cancelled():
                        continue
                    if future.exception() is None:
                        results.append(future.result())
                if results:
                    results = list({row['idx']: row for row in results}.values())
                    results.sort(key=lambda row: row['idx'])
                    seq += 1
                    _write_jsonl_atomic(paths['openie'] / f'part-{seq:06d}.jsonl', results)
                    for row in results:
                        rows[row['idx']] = row
                    state['openie_parts'] = seq
                    state['openie_chunks'] = len(rows)
                    save_state(paths['state'], state)
                _write_jsonl_atomic(paths['failures'], [{'chunk_id': failure.chunk_id, 'stage': failure.stage,
                                                         'error': repr(failure.cause), 'at_utc': now(),
                                                         'saved_from_batch': len(results)}])
                ledger.flush()
                raise SystemExit(
                    f'{failure}; finished batches are checkpointed, re-run the same command to retry only this '
                    f'chunk (see {paths["failures"]})')
            results.sort(key=lambda row: row['idx'])
            seq += 1
            _write_jsonl_atomic(paths['openie'] / f'part-{seq:06d}.jsonl', results)
            for row in results:
                rows[row['idx']] = row
            processed += len(results)
            state['openie_parts'] = seq
            state['openie_chunks'] = len(rows)
            save_state(paths['state'], state)
            ledger.phase('openie', time.monotonic() - started)
            ledger.flush()
            print(json.dumps({'phase': 'openie', 'part': seq, 'done': len(rows), 'total': total,
                              'batch_seconds': round(time.monotonic() - started, 3),
                              'cache_hits': ledger.data['openie']['cache_hits'],
                              'retries': ledger.data['openie']['retries'], 'rss_kib': ledger.data['rss_peak_kib']}),
                  flush=True)
            if len(rows) == total:
                break
    return rows


def consolidate_openie(rag, ledger: CostLedger, paths: dict[str, Path], state: dict,
                       chunk_ids: list[str], rows: dict[str, dict]) -> None:
    missing = [chunk_id for chunk_id in chunk_ids if chunk_id not in rows]
    if missing:
        raise SystemExit(f'OpenIE checkpoint incomplete: {len(missing)} chunk(s) missing; re-run to resume')
    ordered = [rows[chunk_id] for chunk_id in chunk_ids]
    started = time.monotonic()
    write_openie_state(Path(rag.openie_state_path), ordered, rag._current_openie_provenance())
    ledger.phase('openie_consolidate', time.monotonic() - started)
    state['openie_complete'] = True
    state['openie_chunks'] = len(ordered)
    save_state(paths['state'], state)
    ledger.flush()


def expected_graph_texts(chunk_ids: list[str], rows: dict[str, dict]) -> tuple[list[str], list[str]]:
    from hipporag.utils.misc_utils import text_processing, reformat_openie_results, extract_entity_nodes, flatten_facts
    _, triple_results = reformat_openie_results([rows[chunk_id] for chunk_id in chunk_ids])
    chunk_triples = [[text_processing(t) for t in triple_results[chunk_id].triples] for chunk_id in chunk_ids]
    entity_nodes, _ = extract_entity_nodes(chunk_triples)
    facts = flatten_facts(chunk_triples)
    return list(entity_nodes), [str(fact) for fact in facts]


def _insert_batched(store, texts: list[str], persist_batch: int) -> int:
    inserted = 0
    for start in range(0, len(texts), persist_batch):
        store.insert_strings(texts[start:start + persist_batch])
        inserted += len(texts[start:start + persist_batch])
    return inserted


def embedding_phase(rag, ledger: CostLedger, args: argparse.Namespace, paths: dict[str, Path],
                    state: dict, contents: list[str], chunk_ids: list[str],
                    rows: dict[str, dict]) -> tuple[list[str], list[str]]:
    entity_texts, fact_texts = expected_graph_texts(chunk_ids, rows)
    started = time.monotonic()
    for name, store, texts in (
        ('chunk', rag.chunk_embedding_store, contents),
        ('entity', rag.entity_embedding_store, entity_texts),
        ('fact', rag.fact_embedding_store, fact_texts),
    ):
        existing = set(store.get_all_ids())
        pending = [text for text in dict.fromkeys(texts)
                   if _hash_for(store, text) not in existing]
        _insert_batched(store, pending, args.embed_persist)
        ledger.flush()
        print(json.dumps({'phase': 'embedding', 'store': name, 'expected': len(set(texts)),
                          'added': len(pending), 'stored': len(store.get_all_ids())}), flush=True)
    ledger.phase('embedding', time.monotonic() - started)

    if set(rag.chunk_embedding_store.get_all_ids()) != set(chunk_ids):
        raise SystemExit('chunk embedding store does not match the corpus after embedding')
    if set(rag.entity_embedding_store.get_all_ids()) != set(_ids_for(rag.entity_embedding_store, entity_texts)):
        raise SystemExit('entity embedding store does not match the extracted entities')
    if set(rag.fact_embedding_store.get_all_ids()) != set(_ids_for(rag.fact_embedding_store, fact_texts)):
        raise SystemExit('fact embedding store does not match the extracted facts')
    state['embeddings_complete'] = True
    state['embedding_counts'] = {'chunks': len(chunk_ids), 'entities': len(set(entity_texts)),
                                 'facts': len(set(fact_texts))}
    save_state(paths['state'], state)
    return entity_texts, fact_texts


def _hash_for(store, text: str) -> str:
    from hipporag.embedding_store import compute_mdhash_id
    return compute_mdhash_id(text, prefix=store.namespace + '-')


def _ids_for(store, texts: list[str]) -> list[str]:
    return [_hash_for(store, text) for text in texts]


def graph_phase(rag, ledger: CostLedger, paths: dict[str, Path], state: dict, docs) -> None:
    started = time.monotonic()
    rag.index(docs)
    ledger.phase('graph', time.monotonic() - started)
    if rag.graph.vcount() == 0:
        raise SystemExit('graph construction produced no vertices')
    state['graph_complete'] = True
    state['graph'] = {'vertices': rag.graph.vcount(), 'edges': rag.graph.ecount()}
    save_state(paths['state'], state)
    ledger.flush()
    print(json.dumps({'phase': 'graph', 'vertices': rag.graph.vcount(), 'edges': rag.graph.ecount(),
                      'seconds': round(time.monotonic() - started, 3)}), flush=True)


# ---------------------------------------------------------------------------
# Retrieval smoke test and seal
# ---------------------------------------------------------------------------


def pick_question(dataset: str, question_id: str | None) -> dict:
    path = SHARED / '00_1000_query' / f'{dataset}.jsonl'
    questions = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if not questions:
        raise SystemExit(f'no runtime questions: {path}')
    if question_id is None:
        return {key: questions[0][key] for key in ('id', 'question')}
    for row in questions:
        if row.get('id') == question_id:
            return {key: row[key] for key in ('id', 'question')}
    raise SystemExit(f'question id {question_id} not found in {path}')


def smoke_retrieve(dataset: str, index_dir: Path, args: argparse.Namespace, manifest: dict,
                   question: dict, contents: set[str], top_k: int = 5) -> dict:
    from hipporag import HippoRAG
    cfg = smoke_config(dataset, index_dir, args, manifest)
    started = time.monotonic()
    rag = HippoRAG(global_config=cfg)
    try:
        result = rag.retrieve([question['question']], num_to_retrieve=top_k)[0]
        from hipporag.embedding_store import compute_mdhash_id
        docs = list(result.docs)
        scores = [float(score) for score in result.doc_scores]
        chunk_ids = [compute_mdhash_id(doc, 'chunk-') for doc in docs]
        payload = {
            'schema': 'hipporag-index-smoke-v1',
            'dataset': dataset,
            'checked_at_utc': now(),
            'index_dir': str(index_dir),
            'question_id': question.get('id'),
            'question': question['question'],
            'top_k': top_k,
            'returned': len(docs),
            'unique_documents': len(set(docs)),
            'all_documents_in_corpus': all(doc in contents for doc in docs),
            'document_ids': chunk_ids,
            'scores': [round(score, 6) for score in scores],
            'seconds': round(time.monotonic() - started, 3),
            'graph_vertices': int(rag.graph.vcount()),
            'graph_edges': int(rag.graph.ecount()),
        }
    finally:
        rag.close()
    payload['passed'] = bool(
        payload['returned'] == top_k == payload['unique_documents']
        and payload['all_documents_in_corpus']
        and all(doc.strip() for doc in docs)
    )
    return payload


def seal_index(index_dir: Path, dataset: str, extra: dict) -> dict:
    """Write-once read-only seal with a per-file SHA-256 inventory."""
    if (index_dir / SEALED_NAME).exists():
        raise RuntimeError('index is already sealed')
    for stale in list(index_dir.rglob('*.lock')) + list(index_dir.rglob('*.tmp')):
        if stale.is_file():
            stale.unlink()
    items = []
    cache_dir = (index_dir / 'llm_cache').resolve()
    for path in sorted(index_dir.rglob('*')):
        if path.is_symlink():
            raise ValueError(f'symlinks are prohibited in a sealed index: {path}')
        if not path.is_file():
            continue
        rel = path.relative_to(index_dir).as_posix()
        if rel == SEALED_NAME or rel.startswith(SKIP_SEAL_PREFIXES):
            continue
        if path.resolve().is_relative_to(cache_dir) or path.suffix in {'.lock', '.tmp'}:
            continue
        items.append({'path': rel, 'bytes': path.stat().st_size, 'sha256': sha256(path)})
    if not items:
        raise ValueError('no index artifacts to seal')
    payload = {
        'schema_version': 1,
        'dataset': dataset,
        'sealed_at_utc': now(),
        'native_index_manifest': next((item['path'] for item in items
                                       if item['path'].endswith('/index_manifest.json')), None),
        'files': items,
        'file_count': len(items),
        'total_bytes': sum(x['bytes'] for x in items),
        'build': extra,
        'rule': 'write-once; do not rebuild or mutate this index in place',
    }
    # Publish the seal first, then freeze every artifact (the directory itself becomes
    # read-only last so the seal file can still be written).
    _write_json_atomic(index_dir / SEALED_NAME, payload)
    for path in sorted(index_dir.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        if path.resolve().is_relative_to(cache_dir):
            continue
        path.chmod(0o444)
    for path in sorted(index_dir.rglob('*')):
        if path.is_dir() and not path.is_symlink() and not path.resolve().is_relative_to(cache_dir):
            path.chmod(0o555)
    if not index_dir.resolve().is_relative_to(cache_dir):
        index_dir.chmod(0o555)
    return payload


def verify_seal(index_dir: Path) -> dict:
    seal = json.loads((index_dir / SEALED_NAME).read_text(encoding='utf-8'))
    files = seal['files']
    if isinstance(files, dict):
        files = [{'path': rel, 'sha256': digest} for rel, digest in files.items()]
    mismatched = []
    for item in files:
        path = index_dir / item['path']
        if not path.is_file() or sha256(path) != item['sha256']:
            mismatched.append(item['path'])
    readonly_violations = [item['path'] for item in files
                           if (index_dir / item['path']).stat().st_mode & 0o222]
    return {
        'file_count': len(files),
        'mismatched': mismatched,
        'writable_files': readonly_violations,
        'verified': not mismatched and not readonly_violations,
    }


def _report_config(args: argparse.Namespace, manifest: dict, corpus_path: Path, reference: Path,
                   plan: dict) -> dict:
    graph = manifest.get('graph_construction', {})
    return {
        'openie_model': args.openie_model,
        'openie_base_url': args.openie_base_url,
        'openie_workers': args.openie_workers,
        'openie_batch': args.openie_batch,
        'ner_max_tokens': args.ner_max_tokens,
        'ner_max_tokens_cap': args.ner_max_tokens_cap,
        'triple_max_tokens': args.triple_max_tokens,
        'triple_max_tokens_cap': args.triple_max_tokens_cap,
        'chunk_retries': args.chunk_retries,
        'response_format': None,
        'prompt_version': PROMPT_VERSION,
        'prompt_sha256': hashlib.sha256((NER_TEMPLATE.template + TRIPLE_TEMPLATE.template).encode()).hexdigest(),
        'common_config_sha256': sha256(args.common_config),
        'thinking': THINKING_OFF,
        'embedding_model': manifest['embedding']['model_name'],
        'embedding_base_url': manifest['embedding']['base_url'],
        'embedding_batch_size': args.embedding_batch_size,
        'embed_persist': args.embed_persist,
        'synonymy_edge_topk': graph.get('synonymy_edge_topk', 2047),
        'synonymy_edge_sim_threshold': graph.get('synonymy_edge_sim_threshold', 0.8),
        'corpus': str(corpus_path),
        'reference_sealed_manifest': str(reference),
        'llm_bound': args.llm_bound,
        'run_id': args.run_id,
        'index_dir': plan['index_dir'],
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--dataset', choices=DATASETS, required=True)
    p.add_argument('--index-root', type=Path, default=SHARED / '02_indexs',
                   help='new root; <root>/<dataset> is created (default: experiment/shared/02_indexs)')
    p.add_argument('--run-id', default='build-cost-v1',
                   help='report directory name under experiment_results/dense-egr/index-build')
    p.add_argument('--corpus', type=Path, help='content-only corpus JSONL (default: shared corpus for the dataset)')
    p.add_argument('--dataset-jsonl', type=Path, help='optional source JSONL with contexts; enables the projection phase timing')
    p.add_argument('--reference-sealed', type=Path,
                   help='reference SEALED.json whose embedding identity is reused (default: legacy sealed index)')
    p.add_argument('--common-config', type=Path, default=SHARED / 'common_config/common_config.yaml')
    p.add_argument('--openie-base-url', default=None)
    p.add_argument('--openie-model', default=None,
                   help='OpenIE model for the new index (default: Qwen3.5-9B-AWQ-4bit)')
    p.add_argument('--openie-workers', type=int, default=10, help='concurrent OpenIE requests in this build process')
    p.add_argument('--openie-batch', type=int, default=32, help='chunks per persisted OpenIE checkpoint part')
    p.add_argument('--ner-max-tokens', type=int, default=1024, help='initial NER completion budget')
    p.add_argument('--ner-max-tokens-cap', type=int, default=4096, help='escalation cap for a single retried chunk')
    p.add_argument('--triple-max-tokens', type=int, default=768, help='initial triple extraction completion budget')
    p.add_argument('--triple-max-tokens-cap', type=int, default=4096, help='escalation cap for a single retried chunk')
    p.add_argument('--chunk-retries', type=int, default=5, help='per-chunk retries before the build stops')
    p.add_argument('--retry-backoff', type=float, default=3.0, help='base backoff seconds for a chunk retry')
    p.add_argument('--embedding-batch-size', type=int, default=64, help='texts per embedding HTTP request')
    p.add_argument('--embed-persist', type=int, default=4096, help='texts per persisted embedding batch')
    p.add_argument('--llm-bound', type=int, default=400000, help='hard cap on OpenIE requests; exceeding it raises')
    p.add_argument('--smoke-question-id', help='question id for the retrieval smoke test (default: first runtime row)')
    p.add_argument('--smoke-top-k', type=int, default=5)
    p.add_argument('--no-smoke', action='store_true', help='skip the retrieval smoke test (sealing becomes impossible)')
    p.add_argument('--no-seal', action='store_true', help='skip sealing (used for dry runs and tests)')
    p.add_argument('--smoke-only', action='store_true', help='only run the retrieval smoke test on an existing index')
    p.add_argument('--preflight', action='store_true', help='print the plan and exit without building')
    p.add_argument('--max-openie-batches', type=int, default=0,
                   help='test hook: stop after N OpenIE batches and leave a resumable checkpoint')
    args = p.parse_args()

    import yaml
    config = yaml.safe_load(args.common_config.read_text(encoding='utf-8'))['model']
    generation, embedding = config['generate_llm'], config['embedding']
    args.openie_base_url = args.openie_base_url or generation['api_base']
    args.openie_model = args.openie_model or generation['chat_model']
    args.embedding_batch_size = int(embedding['batch_size'])
    os.environ['OPENAI_API_KEY'] = generation.get('api_key', 'EMPTY')
    index_dir = (args.index_root / args.dataset).resolve()
    legacy_root = LEGACY_INDEX_ROOT.resolve()
    if index_dir.is_relative_to(legacy_root):
        raise SystemExit(f'refusing to write into the historical sealed index root: {legacy_root}')
    corpus_path = (args.corpus or (SHARED / '01_corpora' / f'{args.dataset}.txt')).resolve()
    reference = args.common_config.resolve()
    manifest = {'embedding': {'model_name': embedding['embedding_model'],
        'base_url': embedding['api_base'], 'provider': 'openai', 'normalized': True,
        'max_sequence_length': 2048, 'vector_store_type': 'parquet'}}
    paths = checkpoint_paths(index_dir)
    report_dir = OUTPUT / 'index-build' / args.run_id / args.dataset

    plan = {
        'dataset': args.dataset,
        'index_dir': str(index_dir),
        'corpus': str(corpus_path),
        'reference_sealed_manifest': str(reference),
        'report': str(report_dir / 'build_cost.json'),
        'openie_endpoint': args.openie_base_url,
        'openie_model': args.openie_model,
        'openie_workers': args.openie_workers,
        'openie_batch': args.openie_batch,
        'ner_max_tokens': args.ner_max_tokens,
        'triple_max_tokens': args.triple_max_tokens,
        'chunk_retries': args.chunk_retries,
        'llm_bound': args.llm_bound,
        'existing_target': index_dir.exists(),
        'sealed': (index_dir / SEALED_NAME).exists(),
        'smoke': not args.no_smoke,
        'seal': not args.no_seal,
    }
    if args.preflight:
        docs, digest = read_corpus(corpus_path)
        plan.update(chunks=len(docs), corpus_sha256=digest,
                    planned_openie_calls=2 * len(docs),
                    worst_case_openie_calls=2 * len(docs) * (args.chunk_retries + 1),
                    embedding=manifest['embedding'], common_config_sha256=sha256(args.common_config))
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    if plan['sealed'] and not args.smoke_only:
        raise SystemExit(f'target is already sealed: {index_dir}; do not rebuild a sealed index')

    contents, corpus_sha = read_corpus(corpus_path)
    chunk_ids = corpus_chunk_ids(contents)
    expected = {chunk_id: content for chunk_id, content in zip(chunk_ids, contents)}
    if len(expected) != len(chunk_ids):
        raise SystemExit('chunk id collision in corpus')
    runtime_path = SHARED / '00_1000_query' / f'{args.dataset}.jsonl'
    runtime_questions = len([line for line in runtime_path.read_text(encoding='utf-8').splitlines() if line.strip()]) \
        if runtime_path.is_file() else None

    question = pick_question(args.dataset, args.smoke_question_id)
    if args.smoke_only:
        result = smoke_retrieve(args.dataset, index_dir, args, manifest, question, set(contents), args.smoke_top_k)
        out = report_dir / ('sealed_retrieval_check.json' if (index_dir / SEALED_NAME).exists() else 'smoke_retrieval.json')
        atomic(out, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result['passed']:
            raise SystemExit('retrieval smoke test failed')
        print(f'smoke: {out}')
        return

    index_dir.mkdir(parents=True, exist_ok=True)
    paths['root'].mkdir(parents=True, exist_ok=True)
    paths['openie'].mkdir(parents=True, exist_ok=True)

    state = load_state(paths['state'])
    ledger = CostLedger.load(paths['ledger'])
    ledger.call_bound = args.llm_bound
    identity = {'config_sha256': sha256(args.common_config), 'model': args.openie_model,
                'endpoint': args.openie_base_url, 'embedding': manifest['embedding'],
                'prompt_version': PROMPT_VERSION}
    if state.get('build_identity') not in (None, identity):
        raise SystemExit('Build identity changed; refusing incompatible resume')
    state['build_identity'] = identity
    ledger.flush()
    if state.get('corpus_sha256') is None:
        state.update({'dataset': args.dataset, 'corpus_sha256': corpus_sha, 'chunks': len(chunk_ids),
                      'runtime_questions': runtime_questions, 'corpus': str(corpus_path)})
        save_state(paths['state'], state)
    elif state['corpus_sha256'] != corpus_sha:
        raise SystemExit('corpus changed since the checkpointed build started; refusing to mix OpenIE rows')
    state['dataset'] = args.dataset
    state['chunks'] = len(chunk_ids)
    save_state(paths['state'], state)

    if not state.get('graph_complete'):
        from hipporag import HippoRAG
        from hipporag.utils.misc_utils import Chunk

        docs = [Chunk(content=content, metadata={'chunk_id': hashlib.md5(content.encode()).hexdigest()})
                for content in contents]
        cfg = build_config(args.dataset, index_dir, args, manifest)
        started = time.monotonic()
        rag = HippoRAG(global_config=cfg)
        ledger.phase('rag_init', time.monotonic() - started)
        try:
            for store, label in ((rag.chunk_embedding_store, 'chunk'),
                                 (rag.entity_embedding_store, 'entity'),
                                 (rag.fact_embedding_store, 'fact')):
                store.embedding_model = CountingEmbedding(store.embedding_model, ledger, label)
            rows = openie_phase(rag, ledger, args, paths, state, chunk_ids, expected)
            if len(rows) != len(chunk_ids):
                ledger.flush()
                print(json.dumps({'status': 'partial', 'done': len(rows), 'total': len(chunk_ids),
                                  'resume': 're-run the same command'}), flush=True)
                return
            consolidate_openie(rag, ledger, paths, state, chunk_ids, rows)
            if not state.get('embeddings_complete'):
                embedding_phase(rag, ledger, args, paths, state, contents, chunk_ids, rows)
            graph_phase(rag, ledger, paths, state, docs)
        finally:
            rag.close()
            del rag
            gc.collect()
    else:
        print(json.dumps({'phase': 'build', 'status': 'already_complete', 'graph': state.get('graph')}), flush=True)

    if state.get('openie_chunks'):
        # A batch aborted by a stubborn sentence keeps its finished chunks, so the
        # persisted row count (not the in-memory attempt counter) is authoritative.
        ledger.data['openie']['chunks_complete'] = int(state['openie_chunks'])
    report = ledger.report(dataset=args.dataset, index_dir=index_dir, chunks=len(chunk_ids),
                           corpus_sha=corpus_sha, runtime_questions=runtime_questions,
                           index_bytes=sum(f.stat().st_size for f in index_dir.rglob('*') if f.is_file()),
                           index_files=sum(1 for f in index_dir.rglob('*') if f.is_file()))
    report['config'] = _report_config(args, manifest, corpus_path, reference, plan)
    report['checkpoints'] = {'state': str(paths['state']), 'openie_parts': state.get('openie_parts'),
                             'ledger': str(paths['ledger'])}

    smoke = None
    if not args.no_smoke:
        smoke = smoke_retrieve(args.dataset, index_dir, args, manifest, question, set(contents), args.smoke_top_k)
        atomic(paths['smoke'], smoke)
        if not smoke['passed']:
            ledger.flush()
            atomic(report_dir / 'build_cost.json', {**report, 'smoke': smoke, 'status': 'smoke_failed'})
            raise SystemExit(f'retrieval smoke test failed on {index_dir}; index left unsealed for diagnosis')
        print(json.dumps({'smoke': 'passed', 'question_id': smoke['question_id'],
                          'returned': smoke['returned'], 'seconds': smoke['seconds']}), flush=True)

    seal_info = None
    sealed_smoke = None
    verification = None
    if not args.no_seal:
        if smoke is None:
            raise SystemExit('refusing to seal without a passing retrieval smoke test')
        started = time.monotonic()
        seal_info = seal_index(index_dir, args.dataset, {
            'corpus_sha256': corpus_sha,
            'chunks': len(chunk_ids),
            'openie_model': args.openie_model,
            'smoke_question_id': smoke['question_id'],
            'build_cost_report': str(report_dir / 'build_cost.json'),
        })
        ledger.phase('seal', time.monotonic() - started)
        verification = verify_seal(index_dir)
        if not verification['verified']:
            raise SystemExit(f'seal verification failed: {verification}')
        sealed_smoke = smoke_retrieve(args.dataset, index_dir, args, manifest, question, set(contents), args.smoke_top_k)
        atomic(report_dir / 'sealed_retrieval_check.json', sealed_smoke)
        if not sealed_smoke['passed']:
            raise SystemExit('post-seal read-only retrieval failed')
        print(json.dumps({'seal': 'verified', 'files': seal_info['file_count'],
                          'bytes': seal_info['total_bytes'], 'inventory': verification}), flush=True)

    ledger.data['rss_peak_kib'] = max(int(ledger.data['rss_peak_kib']),
                                      resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    report = ledger.report(dataset=args.dataset, index_dir=index_dir, chunks=len(chunk_ids),
                           corpus_sha=corpus_sha, runtime_questions=runtime_questions,
                           index_bytes=sum(f.stat().st_size for f in index_dir.rglob('*') if f.is_file()),
                           index_files=sum(1 for f in index_dir.rglob('*') if f.is_file()))
    report['config'] = _report_config(args, manifest, corpus_path, reference, plan)
    report['checkpoints'] = {'state': str(paths['state']), 'openie_parts': state.get('openie_parts'),
                             'ledger': str(paths['ledger'])}
    report['smoke'] = smoke
    report['sealed_retrieval_check'] = sealed_smoke
    report['seal'] = None if seal_info is None else {
        'sealed_at_utc': seal_info['sealed_at_utc'],
        'file_count': seal_info['file_count'],
        'total_bytes': seal_info['total_bytes'],
        'verification': verification,
    }
    report['sealed'] = seal_info is not None
    report['status'] = 'complete' if seal_info is not None else 'built_unsealed'
    _write_json_atomic(report_dir / 'build_cost.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f'report: {report_dir / "build_cost.json"}')


if __name__ == '__main__':
    main()
