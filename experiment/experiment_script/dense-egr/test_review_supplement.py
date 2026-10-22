"""Deterministic tests: no services, model calls, Gold files, or index loads."""
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
import review_supplement as runtime
from score_review_supplement import evidence_metrics


class SupplementTests(unittest.TestCase):
    def test_dense_exact_rerank_order(self):
        class Store:
            def get_row(self, key): return {'content':'passage-'+str(key)}
        rag=SimpleNamespace(dense_passage_retrieval=lambda q:(list(range(40)),[1-i/40 for i in range(40)]),
            passage_node_keys=list(range(40)),chunk_embedding_store=Store(),query_to_embedding={'passage':{}},
            passage_reranker=SimpleNamespace(rerank=lambda q,pool,k,strict:[9,1,2,8,0]))
        selected,meta=runtime.dense_select(rag,'question')
        self.assertEqual(selected,['passage-9','passage-1','passage-2','passage-8','passage-0'])
        self.assertEqual(len(meta['pool_ids']),30)
        self.assertIsNone(meta['reranker_tokens'])
        rag.passage_reranker.rerank=lambda *a,**k:[1,1,2,3,4]
        with self.assertRaises(ValueError): runtime.dense_select(rag,'question')

    def test_allowlist_rejects_gold(self):
        row={'id':'q1','question':'Q','native20':list(map(str,range(20))),'plans':['Q'],
             'native_answer':'A','native_usage':{'prompt_tokens':2,'completion_tokens':1},'snapshot_sha256':'x'}
        runtime.assert_runtime(row)
        with self.assertRaises(ValueError): runtime.assert_runtime({**row,'answers':['GOLD']})

    def test_metric_denominators(self):
        m=evidence_metrics(['b','x','a'],{'a','b'})
        self.assertEqual(m['recall_at_1'],.5); self.assertEqual(m['e_r'],1)
        self.assertEqual(m['full_support_at_5'],1)
        with self.assertRaises(ValueError): evidence_metrics(['a','a'],{'a'})
        with self.assertRaises(ValueError): evidence_metrics([],set())

    def test_usage_missing_is_not_zero(self):
        calls=runtime.Calls(); calls.start()
        fn=calls.wrap(lambda:('A',{'prompt_tokens':8,'completion_tokens':2},False),'qa')
        fn();self.assertEqual(runtime.totals(calls.events())['prompt_tokens'],8)
        invalid=calls.wrap(lambda:('A',{},False),'qa')
        with self.assertRaises(ValueError): invalid()

    def test_success_only_resume(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'item.json'
            self.assertFalse(runtime.reusable(p,'c','q'))
            p.write_text(json.dumps({'id':'q','contract':'c','status':'failed'}))
            self.assertFalse(runtime.reusable(p,'c','q'))
            p.write_text(json.dumps({'id':'q','contract':'c','status':'success'}))
            self.assertTrue(runtime.reusable(p,'c','q'))
            with self.assertRaises(ValueError): runtime.reusable(p,'wrong','q')

    def test_bounded_worker_execution(self):
        seen=[]
        runtime.bounded_map(seen.append,range(25),3)
        self.assertEqual(sorted(seen),list(range(25)))

if __name__=='__main__': unittest.main()
