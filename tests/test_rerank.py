import unittest

from hipporag.rerank import DSPyFilter


class DSPyFilterParseTest(unittest.TestCase):
    def make_filter(self):
        instance = DSPyFilter.__new__(DSPyFilter)
        instance.last_usage = {}
        return instance

    def test_parse_filter_distinguishes_valid_empty_from_nonempty(self):
        filter_ = self.make_filter()
        facts, status = filter_.parse_filter(
            '[[ ## fact_after_filter ## ]]\n{"fact": []}\n\n[[ ## completed ## ]]'
        )
        self.assertEqual(facts, [])
        self.assertEqual(status, "valid_empty")

        facts, status = filter_.parse_filter(
            '[[ ## fact_after_filter ## ]]\n{"fact": [["a", "r", "b"]]}\n\n[[ ## completed ## ]]'
        )
        self.assertEqual(facts, [["a", "r", "b"]])
        self.assertEqual(status, "valid_nonempty")

    def test_parse_filter_rejects_missing_or_malformed_fact_payload(self):
        filter_ = self.make_filter()
        for response, expected in (
            ('[[ ## completed ## ]]', "missing_fact_field"),
            ('[[ ## fact_after_filter ## ]]\n{"fact": [["a", "r", "b")]}', "parse_error"),
            ('[[ ## fact_after_filter ## ]]\n{"wrong": []}', "parse_error"),
            (None, "parse_error"),
        ):
            with self.subTest(expected=expected):
                facts, status = filter_.parse_filter(response)
                self.assertEqual(facts, [])
                self.assertEqual(status, expected)

    def test_rerank_reports_parse_error_without_selecting_a_fact(self):
        filter_ = self.make_filter()
        filter_.llm_call = lambda question, facts: '[[ ## fact_after_filter ## ]]\n{"fact": [["a", "r", "b")]} '
        indices, facts, metadata = filter_.rerank(
            "question", [("a", "r", "b")], [9], len_after_rerank=1
        )
        self.assertEqual(indices, [])
        self.assertEqual(facts, [])
        self.assertEqual(metadata["parse_status"], "parse_error")


if __name__ == "__main__":
    unittest.main()
