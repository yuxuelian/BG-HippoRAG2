import unittest
from hipporag.decomposition_audit import audit_plan
class Tests(unittest.TestCase):
 def test_marks_without_rewriting(self):
  plan=['Who made it?','Is that person the owner?']
  before=list(plan);flags=audit_plan('What company made the object?',plan)
  self.assertIn('verification_not_target_answer:2',flags);self.assertEqual(plan,before)
 def test_invalid(self):
  self.assertEqual(audit_plan('Original',['Original']),['invalid_array'])
if __name__=='__main__':unittest.main()
