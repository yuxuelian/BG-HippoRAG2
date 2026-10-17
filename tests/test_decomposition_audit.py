import unittest
from hipporag.decomposition_audit import audit_plan
class Tests(unittest.TestCase):
 def test_marks_without_rewriting(self):
  plan=['Who made it?','Is that person the owner?']
  before=list(plan);flags=audit_plan('What company made the object?',plan)
  self.assertIn('verification_needs_final_synthesis:2',flags);self.assertEqual(plan,before)
 def test_four_step_comparison_is_not_automatically_redundant(self):
  plan=['Who directed A?','Who directed B?','When was that person from subquestion 1 born?','When was that person from subquestion 2 born?']
  self.assertEqual(audit_plan('Which film has the older director, A or B?',plan),[])
 def test_invalid(self):
  self.assertEqual(audit_plan('Original',['Original']),['invalid_array'])
if __name__=='__main__':unittest.main()
