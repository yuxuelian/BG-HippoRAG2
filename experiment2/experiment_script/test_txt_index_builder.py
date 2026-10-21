"""Offline regression tests for the TXT index adapter (no model calls)."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('builder', Path(__file__).with_name('10_build_index_cost.py'))
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class AdapterTests(unittest.TestCase):
    def test_txt_colons_dedupe(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.txt'
            path.write_text('Title: body: colon\n\nTitle: body: colon\nOther: text\n')
            self.assertEqual(builder.read_corpus(path)[0], ['Title\nbody: colon', 'Other\ntext'])

    def test_plain_contract(self):
        self.assertEqual(builder.parse_plain('Entity: Paris\nEnd', 'ner'), {'named_entities': ['Paris']})
        self.assertEqual(builder.parse_plain('None\nEnd', 'triple'), {'triples': []})
        self.assertEqual(builder.parse_plain('Subject: A\nRelation: knows\nObject: B\nEnd', 'triple'),
                         {'triples': [['A', 'knows', 'B']]})
        for raw in ('Entity: A', 'unexpected\nEnd', 'End'):
            with self.assertRaises(ValueError):
                builder.parse_plain(raw, 'ner')

    def test_live_txt_boundaries(self):
        for dataset in builder.DATASETS:
            docs, digest = builder.read_corpus(builder.SHARED / '01_corpora' / f'{dataset}.txt')
            self.assertGreater(len(docs), 5)
            self.assertEqual(len(docs), len(set(docs)))
            self.assertEqual(len(digest), 64)


if __name__ == '__main__':
    unittest.main()
