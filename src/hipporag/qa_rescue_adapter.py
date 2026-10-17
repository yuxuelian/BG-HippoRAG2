"""HippoRAG adapter: independent Native/Dense retrieval and HTTP-only QA/SEF.

Shared index belongs to HippoRAG. Adapter and HTTP clients are per-query and
closed after each run; no global query state or model weights are created.
"""
import json
import hashlib
from pathlib import Path
import httpx
from .qa_rescue import Passage, ProtocolError, RescueSettings, SequentialRescue, merge_passages, select_initial
from .utils.misc_utils import compute_mdhash_id
from .thinking_config import component_generation_body


class HippoRescueAdapter:
    def __init__(self, rag):
        self.rag = rag; self.config = rag.global_config
        self.http = httpx.Client(timeout=120, follow_redirects=False)
        self.planner_client = None

    def close(self):
        if self.planner_client is not None: self.planner_client.close()
        self.http.close()

    def branches(self, question, native_k, dense_k, round_number=0, native_solution=None):
        rag = self.rag; cfg = self.config
        if native_solution is None:
            native_solution = rag.retrieve([question], num_to_retrieve=native_k)[0]
        native = []
        for rank, text in enumerate(native_solution.docs[:native_k], 1):
            native.append(Passage(compute_mdhash_id(text, prefix='chunk-'), text,
                [{'branch': 'native', 'rank': rank, 'query': question, 'round': round_number}]))
        dense = []
        if dense_k:
            ids, _ = rag.dense_passage_retrieval(question)
            keys = [rag.passage_node_keys[int(i)] for i in ids[:cfg.qa_dense_candidate_top_k]]
            texts = [rag.chunk_embedding_store.get_row(k)['content'] for k in keys]
            indices = rag.passage_reranker.rerank(question, texts, dense_k, strict=True)
            for rank, i in enumerate(indices, 1):
                dense.append(Passage(keys[i], texts[i],
                    [{'branch': 'dense', 'rank': rank, 'raw_rank': i + 1, 'query': question, 'round': round_number}]))
        return native, dense

    def initial(self, question, native_solution=None):
        cfg = self.config
        native, dense = self.branches(question, cfg.qa_top_k, cfg.qa_dense_top_k, native_solution=native_solution)
        score = None
        if cfg.sef_enabled:
            response = self.http.get(cfg.sef_endpoint.rstrip('/') + '/status'); response.raise_for_status(); status = response.json()
            if status.get('status') != 'ok' or status.get('checkpoint') != cfg.sef_checkpoint or status.get('max_length') != 2048 or status.get('model_type') != 'modernbert':
                raise ProtocolError('SEF service/checkpoint/length mismatch')
            def score(p):
                response = self.http.post(cfg.sef_endpoint.rstrip('/') + '/score', json={
                    'candidate_id': p.id, 'input_text': f'<question>{question}</question><context>{p.text}</context>'})
                response.raise_for_status(); obj = response.json()
                if obj.get('candidate_id') != p.id or obj.get('model_checkpoint') != cfg.sef_checkpoint:
                    raise ProtocolError('SEF response identity mismatch')
                return obj['probability']
        passages, trace = select_initial(native, dense, cfg.native_keep_top_k, score, cfg.sef_threshold)
        trace.update({'native_ids': [p.id for p in native], 'dense_ids': [p.id for p in dense]})
        return passages, trace

    def retrieve(self, seed, round_number):
        native, dense = self.branches(seed, self.config.rescue_native_top_k, self.config.rescue_dense_top_k, round_number)
        return merge_passages(native, dense)  # NEVER SEF, even if initial SEF enabled.

    def token_count(self, messages):
        cfg = self.config
        if not cfg.qa_tokenizer_url: raise ValueError('Exact QA tokenizer URL is required; no character-count approximation')
        r = self.http.post(cfg.qa_tokenizer_url, json={'model': cfg.llm_name, 'messages': messages,
            'add_generation_prompt': True, 'chat_template_kwargs': component_generation_body(
                self.config.llm_extra_body, 'QA tokenizer')['chat_template_kwargs']})
        r.raise_for_status(); count = r.json().get('count')
        if type(count) is not int: raise ProtocolError('Tokenizer endpoint must return count')
        return count

    def llm(self, messages, schema, budget):
        kwargs = {} if schema is None else {'response_format': {'type': 'json_schema', 'json_schema': {'name': 'qa_rescue', 'strict': True, 'schema': schema}}}
        result = self.rag.qa_llm.infer(messages, temperature=0, max_tokens=budget,
            extra_body=component_generation_body(self.config.llm_extra_body, 'QA'), **kwargs)
        if not isinstance(result, (tuple, list)) or len(result) < 2: raise ProtocolError('Invalid LLM adapter response')
        return result[0], {**result[1], 'cache_hit': result[2] if len(result) > 2 else False}

    def run(self, solution, emit=None):
        cfg = self.config
        # Reject a misspelled/unsupported model before spending any query calls.
        endpoint = cfg.llm_base_url.rstrip('/')
        response = self.http.get(endpoint + '/models'); response.raise_for_status()
        if cfg.llm_name not in [m['id'] for m in response.json().get('data', [])]:
            raise ProtocolError('QA endpoint model identity mismatch')
        if cfg.planner_model_name:
            from .question_planner import QuestionPlanner
            self.planner_client = QuestionPlanner(cfg.planner_model_name, cfg.planner_base_url,
                                                  cfg.planner_api_key_env, cfg.planner_json_mode, cfg.planner_timeout, cfg.planner_extra_body)
        initial, selection = self.initial(solution.question, solution)
        settings = RescueSettings(rounds_per_step=cfg.rescue_rounds_per_step,
            rounds_per_question=cfg.rescue_rounds_per_question, max_calls=cfg.rescue_max_calls,
            input_tokens=cfg.qa_input_token_limit, context_window=cfg.qa_context_window,
            plan_tokens=cfg.rescue_plan_tokens, answer_tokens=cfg.rescue_answer_tokens,
            seed_tokens=cfg.rescue_seed_tokens)
        result = SequentialRescue(self.llm, self.retrieve, self.token_count, settings, emit,
                                  planner=self.planner_client,
                                  output_protocol=cfg.rescue_output_protocol,
                                  repair_mode=cfg.rescue_repair_mode).run(solution.question, initial)
        result['initial_selection'] = selection
        result['initial_context_ids'] = [p.id for p in initial]
        return result

    def run_persisted(self, solution):
        from .qa_rescue_store import QueryStore
        if not self.config.qa_trace_dir:
            return self.run(solution)
        index_path = Path(self.rag.index_manifest_path)
        contract = {
            'config': {k: v for k, v in vars(self.config).items() if k not in
                ('qa_workers', 'qa_trace_dir', 'qdrant_api_key', 'milvus_token')},
            # Credential contents must never enter persisted contracts.
            'credential_identity': 'excluded',
            'initial_native_docs': solution.docs,
            'index_manifest_sha256': hashlib.sha256(index_path.read_bytes()).hexdigest(),
            'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                (Path(__file__), Path(__file__).with_name('qa_rescue.py'), Path(__file__).with_name('HippoRAG.py'),
                 Path(__file__).with_name('passage_rerank.py'), Path(__file__).with_name('question_planner.py'), Path(__file__).with_name('thinking_config.py'),
                 Path(__file__).parent / 'utils/config_utils.py')},
        }
        root = Path(self.config.qa_trace_dir).resolve()
        index_root = index_path.parent.resolve()
        if root == index_root or index_root in root.parents:
            raise ValueError('QA trace output cannot be inside the index')
        store = QueryStore(root, solution.question, contract)
        old = store.completed()
        if old is not None:
            old['context'] = [Passage(**p) for p in old['context']]
            return old
        trace_path = root / 'traces' / f'{store.id}.json'
        if trace_path.exists():
            # Never reissue uncertain requests after a crash without explicit audit.
            raise ProtocolError('Incomplete previous query trace; inspect requests before a new run')
        result = self.run(solution, emit=store.emit)
        store.save({**result, 'context': [{'id': p.id, 'text': p.text, 'sources': p.sources} for p in result['context']]})
        return result
