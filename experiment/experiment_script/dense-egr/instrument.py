"""Lightweight per-question cost/latency instrumentation.

Wraps retrieval, dense retrieval, reranker and embedding entry points of one
HippoRAG instance. It never changes control flow or adds model calls; it only
times and counts calls that the pipeline already performs.
"""
from __future__ import annotations
import time


class Meter:
    def __init__(self):
        self.phases = {}
        self.counts = {'retrieve_calls': 0, 'dense_retrieval_calls': 0, 'reranker_calls': 0,
                       'embedding_calls': 0, 'qa_calls': 0}
        self._stack = {}

    def _add(self, name, seconds):
        self.phases[name] = self.phases.get(name, 0.0) + seconds

    def timed(self, name, counter=None):
        def decorator(fn):
            def wrapper(*a, **kw):
                if counter:
                    self.counts[counter] = self.counts.get(counter, 0) + 1
                started = time.monotonic()
                try:
                    return fn(*a, **kw)
                finally:
                    self._add(name, time.monotonic() - started)
            return wrapper
        return decorator

    def patch(self, rag):
        rag.retrieve = self.timed('retrieve_seconds', 'retrieve_calls')(rag.retrieve)
        if hasattr(rag, 'dense_passage_retrieval'):
            rag.dense_passage_retrieval = self.timed('dense_retrieval_seconds', 'dense_retrieval_calls')(rag.dense_passage_retrieval)
        reranker = getattr(rag, 'passage_reranker', None)
        if reranker is not None and hasattr(reranker, 'rerank'):
            reranker.rerank = self.timed('rerank_seconds', 'reranker_calls')(reranker.rerank)
        emb = getattr(rag, 'embedding_model', None)
        if emb is not None:
            if hasattr(emb, 'encode'):
                emb.encode = self.timed('embedding_seconds', 'embedding_calls')(emb.encode)
            if hasattr(emb, 'batch_encode'):
                emb.batch_encode = self.timed('embedding_seconds', 'embedding_calls')(emb.batch_encode)
        qa = getattr(rag, 'qa_llm', None)
        if qa is not None and hasattr(qa, 'infer'):
            qa.infer = self.timed('qa_seconds', 'qa_calls')(qa.infer)
        return self

    def report(self):
        return {**{k: round(v, 6) for k, v in self.phases.items()}, **self.counts}
