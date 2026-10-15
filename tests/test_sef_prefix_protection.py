"""No model/API calls: protected branch prefixes and ordered SEF selection."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiment/experiment_script/modernbert-sef'))
from sef_selection import policy_from_config,protected_keys,select_with_protection

class PrefixTests(unittest.TestCase):
    def test_native(self):
        pool=[str(i) for i in range(20)]
        p=protected_keys(pool,pool,[],policy_from_config({}))
        self.assertEqual(p,pool[:5])
        scores=[{'key':k,'probability':0.} for k in pool[5:]]
        self.assertEqual(select_with_protection(pool,p,scores,.2),(pool[:5],False))
    def test_dcd_branch_rank_not_merged_position(self):
        native=['a','b','c','d','e','f'];dense=['d','g','h','i','j','a']
        pool=native+[k for k in dense if k not in native]
        p=protected_keys(pool,native,dense,policy_from_config({}))
        self.assertEqual(p,['a','b','c','d','e','g','h','i','j'])
        self.assertEqual(select_with_protection(pool,p,[{'key':'f','probability':.8}],.2),(pool,False))
    def test_short_pool_all_protected(self):
        p=protected_keys(['a','b'],['a'],['b'],policy_from_config({}))
        self.assertEqual(select_with_protection(['a','b'],p,[],.9),(['a','b'],False))
    def test_zero_legacy_selection(self):
        cfg=policy_from_config({'sef_selection':{'native_keep_top_k':0,'dense_keep_top_k':0}})
        p=protected_keys(['a','b'],['a','b'],[],cfg)
        self.assertEqual(select_with_protection(['a','b'],p,[{'key':'a','probability':.1},{'key':'b','probability':.2}],.9),(['b'],True))
    def test_independent_configuration(self):
        cfg=policy_from_config({'sef_selection':{'native_keep_top_k':1,'dense_keep_top_k':2}})
        self.assertEqual(protected_keys(['a','b','c'],['a','b'],['b','c'],cfg),['a','b','c'])
    def test_invalid_policy_and_score_mapping(self):
        for k in (-1,True,1.5):
            with self.assertRaises(ValueError):policy_from_config({'sef_selection':{'native_keep_top_k':k}})
        with self.assertRaises(ValueError):select_with_protection(['a','b'],['a'],[{'key':'a','probability':.2}],.2)
        with self.assertRaises(ValueError):protected_keys(['a'],['b'],[],policy_from_config({}))

if __name__=='__main__':unittest.main()
