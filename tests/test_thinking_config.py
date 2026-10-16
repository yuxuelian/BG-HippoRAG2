import unittest
from hipporag.thinking_config import effective_thinking,component_generation_body
from hipporag.question_planner import QuestionPlanner

class Tests(unittest.TestCase):
 def test_single_flag_normalized(self):
  x=effective_thinking({'chat_template_kwargs':{'enable_thinking':False},'other':1})
  self.assertFalse(x['enable_thinking']);self.assertEqual(x['other'],1)
 def test_true_is_preserved_not_overridden(self):
  x=component_generation_body({'enable_thinking':True},'planner')
  self.assertTrue(x['enable_thinking']);self.assertTrue(x['chat_template_kwargs']['enable_thinking'])
 def test_false_default_preserved(self):
  x=component_generation_body({},'planner');self.assertFalse(x['enable_thinking'])
 def test_conflict_rejected(self):
  with self.assertRaises(ValueError):effective_thinking({'enable_thinking':True,'chat_template_kwargs':{'enable_thinking':False}})
 def test_nonbool_rejected(self):
  with self.assertRaises(ValueError):effective_thinking({'enable_thinking':1})
 def test_planner_accepts_thinking_without_network(self):
  p=QuestionPlanner('model','https://example.com/v1',extra_body={'enable_thinking':True})
  self.assertTrue(p.extra_body['enable_thinking']);p.close()

if __name__=='__main__':unittest.main()
