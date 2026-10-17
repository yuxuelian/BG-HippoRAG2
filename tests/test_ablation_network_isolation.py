"""Model-free failure classification test without importing/loading RAG indexes."""
import ast
from pathlib import Path
import unittest

class NetworkIsolationTests(unittest.TestCase):
    def test_external_uncertainty_is_isolated_but_identity_errors_stop(self):
        source=Path('experiment/experiment_script/ablation/ABL02-dsrr-only/feedback_v2_dataset.py').read_text()
        tree=ast.parse(source)
        selected=[n for n in tree.body if getattr(n,'name',None) in ('PlannerUnavailable','isolated_item_failure')]
        class OutputError(ValueError):pass
        class RunnerError(ValueError):pass
        scope={'ProtocolError':RunnerError,'DSRRProtocolError':OutputError}
        exec(compile(ast.Module(body=selected,type_ignores=[]),'<classifier>','exec'),scope)
        isolated=scope['isolated_item_failure']
        self.assertTrue(isolated(scope['PlannerUnavailable']('no resend')))
        self.assertTrue(isolated(OutputError('answer did not finish normally')))
        self.assertFalse(isolated(RunnerError('Global plan request mismatch')))
        self.assertFalse(isolated(RunnerError('Global external3000 budget exhausted')))
        self.assertFalse(isolated(RuntimeError('index corruption')))
        self.assertIn("except (httpx.TransportError,httpx.HTTPStatusError) as error:",source)
        self.assertIn("'counts_against_cap':True",source)
        self.assertIn("raise PlannerUnavailable('Plan already sent but incomplete; never resend')",source)
        self.assertIn('consecutive_bad_batches>=2',source)

if __name__=='__main__':unittest.main()
