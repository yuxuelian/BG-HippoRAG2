import unittest

from hipporag.passage_rerank import PassageReranker


class PassageRerankerTest(unittest.TestCase):
    def test_returns_valid_unique_indices_in_model_order(self):
        class FakeLLM:
            def infer(self, messages):
                return ('{"indices": [2, 2, 0, 9, 1]}', {}, False)

        result = PassageReranker(FakeLLM()).rerank("q", ["a", "b", "c"], 2)
        self.assertEqual(result, [2, 0])

    def test_invalid_response_falls_back_to_dense_order(self):
        class FakeLLM:
            def infer(self, messages):
                return ("not-json", {}, False)

        result = PassageReranker(FakeLLM()).rerank("q", ["a", "b", "c"], 2)
        self.assertEqual(result, [0, 1])


if __name__ == "__main__":
    unittest.main()
