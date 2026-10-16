import unittest
from hipporag.thinking_config import effective_thinking,permitted_generation_body
from hipporag.question_planner import QuestionPlanner

class Tests(unittest.TestCase):
 def test_single_flag_normalized(self):
  x=effective_thinking({'chat_template_kwargs':{'enable_thinking':False},'other':1})
  self.assertFalse(x['enable_thinking']);self.assertEqual(x['other'],1)
 def test_true_not_silently_disabled(self):
  x=effective_thinking({'enable_thinking':True});self.assertTrue(x['chat_template_kwargs']['enable_thinking'])
  with self.assertRaisesRegex(ValueError,'prohibited'):permitted_generation_body(x,'planner')
 def test_conflict_rejected(self):
  with self.assertRaises(ValueError):effective_thinking({'enable_thinking':True,'chat_template_kwargs':{'enable_thinking':False}})
 def test_no_request_on_policy_block(self):
  with self.assertRaisesRegex(ValueError,'prohibited'):QuestionPlanner('model','https://example.com/v1',extra_body={'enable_thinking':True})
if __name__=='__main__':unittest.main()
