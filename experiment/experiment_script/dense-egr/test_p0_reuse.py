"""Offline repair-contract tests; no model/index imports."""
import copy
import unittest
from repair_p0_inplace import compatible, trace_plan

class ReuseTests(unittest.TestCase):
 def setUp(self):
  self.ids=['a','b','c','d','e'];self.plan=['step']
  self.x={'answer':'result','initial_context_ids':self.ids,'context_ids':self.ids,
   'metadata':{'native_answer':'base','egr_chain_called':True},
   'trace':{'events':[{'kind':'joint_request','context_ids':self.ids,
      'messages':[{'content':'Input JSON:\n{"sub_queries":["step"]}'}]}]}}
 def test_exact(self):self.assertTrue(compatible(self.x,self.ids,self.plan,'base','egr'))
 def test_plan_mismatch(self):self.assertFalse(compatible(self.x,self.ids,['different'],'base','egr'))
 def test_native_answer_mismatch(self):self.assertFalse(compatible(self.x,self.ids,self.plan,'other','egr'))
 def test_actual_context_mismatch(self):
  x=copy.deepcopy(self.x);x['trace']['events'][0]['context_ids']=list(reversed(self.ids))
  self.assertFalse(compatible(x,self.ids,self.plan,'base','egr'))
 def test_bypass_does_not_depend_on_unused_plan(self):
  x=copy.deepcopy(self.x);x['metadata']['egr_chain_called']=False;x['trace']=None
  self.assertTrue(compatible(x,self.ids,['different'],'base','egr'))
  self.assertFalse(compatible(x,self.ids,['different'],'base','full-chain'))

if __name__=='__main__':unittest.main()
