import unittest
from types import SimpleNamespace

import numpy as np

from hipporag.HippoRAG import HippoRAG
from hipporag.StandardRAG import StandardRAG
from hipporag.utils.misc_utils import QuerySolution


class QAContextMergeTest(unittest.TestCase):
    def make_rag(self, cls):
        rag = cls.__new__(cls)
        rag.global_config = SimpleNamespace(
            dense_enabled=True, qa_top_k=2, qa_dense_top_k=2, qa_dense_candidate_top_k=3
        )
        rag.passage_node_keys = ["p0", "p1", "p2"]
        passages = {
            "p0": {"content": "final-0"},
            "p1": {"content": "shared"},
            "p2": {"content": "dense-1"},
        }
        rag.chunk_embedding_store = SimpleNamespace(
            get_row=lambda key: passages[key]
        )
        rag.dense_passage_retrieval = lambda query: (
            np.asarray([1, 2, 0]), np.asarray([0.9, 0.8, 0.7])
        )
        rag.passage_reranker = SimpleNamespace(rerank=lambda query, passages, top_k, strict=False: [1, 2])
        return rag

    def test_hipporag_merges_final_and_dense_passages_without_duplicates(self):
        rag = self.make_rag(HippoRAG)
        solution = QuerySolution(question="q", docs=["final-0", "shared", "ignored"])
        self.assertEqual(rag._get_qa_passages(solution), ["final-0", "shared", "dense-1"])

    def test_standard_rag_supports_disabling_dense_merge(self):
        rag = self.make_rag(StandardRAG)
        rag.global_config.qa_dense_top_k = 0
        solution = QuerySolution(question="q", docs=["final-0", "shared", "ignored"])
        self.assertEqual(rag._get_qa_passages(solution), ["final-0", "shared"])


if __name__ == "__main__":
    unittest.main()
