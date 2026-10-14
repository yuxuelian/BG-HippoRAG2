"""Pure threshold protocol checks, no model/API calls."""
import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('dev', HERE / '40_dev_threshold_smoke.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class ThresholdTests(unittest.TestCase):
    def test_no_deletion_reference(self):
        c = [{'id': 'a', 'score': .001}, {'id': 'b', 'score': .8}]
        selected, fallback = module.decision(c, 0.)
        self.assertEqual(selected, c); self.assertFalse(fallback)

    def test_order_preserved_and_boundary_included(self):
        c = [{'id': 'a', 'score': .9}, {'id': 'b', 'score': .009}, {'id': 'c', 'score': .001}]
        selected, _ = module.decision(c, .009)
        self.assertEqual([x['id'] for x in selected], ['a', 'b'])

    def test_fallback(self):
        c = [{'id': 'a', 'score': .001}, {'id': 'b', 'score': .002}]
        selected, fallback = module.decision(c, .03)
        self.assertEqual(selected[0]['id'], 'b'); self.assertTrue(fallback)

    def test_threshold_names_do_not_collide(self):
        self.assertNotEqual(f'tau-{.003:.6f}', f'tau-{.009:.6f}')


if __name__ == '__main__': unittest.main()
