import unittest
from hipporag.plan_review import validate,accepted,review_request,repair_request,CHECKS
from hipporag.qa_rescue import ProtocolError
class Tests(unittest.TestCase):
 def test_single_valid(self):self.assertTrue(validate({'subquestions':['Find entity?']}))
 def test_duplicate_invalid(self):self.assertFalse(validate({'subquestions':['Q','Q']}))
 def test_review_rejects_missing_constraint(self):
  r={'checks':{k:True for k in CHECKS},'issue_codes':[]};self.assertTrue(accepted(r));r['checks']['qualifiers']=False;self.assertFalse(accepted(r))
 def test_question_plan_only(self):
  import json
  m,s=review_request('q',{'subquestions':['a']});self.assertEqual(set(json.loads(m[-1]['content'])),{'question','plan'})
if __name__=='__main__':unittest.main()
