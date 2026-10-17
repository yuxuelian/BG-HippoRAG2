import json
import unittest
from hipporag.qa_rescue import SequentialRescue,Passage,RescueSettings

class Tests(unittest.TestCase):
 def engine(self,outputs,retrieve,settings=None,counter=None):
  self.requests=[]
  def llm(m,s,b):
   self.requests.append(m)
   return next(outputs),{'finish_reason':'stop','prompt_tokens':1,'completion_tokens':1,'total_tokens':2}
  return SequentialRescue(llm,retrieve,counter or (lambda m:10),settings or RescueSettings(),output_protocol='lines_v1',repair_mode=True)
 def test_duplicate_seed_repaired_once_with_feedback(self):
  no='Answer: Unknown\nAnswerable: no\nEvidence: none';yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  queries=[]
  engine=self.engine(iter([no,'Query: first',no,'Query: first','Query: second',yes,yes]),lambda q,r:queries.append(q) or [])
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(queries,['first','second']);self.assertEqual(out['rescue_rounds'],2)
  self.assertIn('retrieval_feedback',json.loads(self.requests[4][1]['content']))
 def test_fallback_call_reserved(self):
  no='Answer: Unknown\nAnswerable: no\nEvidence: none';yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  engine=self.engine(iter([no,yes]),lambda *a:self.fail(),RescueSettings(max_calls=2))
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertTrue(out['fallback']);self.assertEqual(out['answer'],'A');self.assertEqual(len(out['calls']),2)
 def test_budget_fit_preserves_store(self):
  yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  def count(messages):return 10+100*len(json.loads(messages[-1]['content']).get('context_all',[]))
  engine=self.engine(iter([yes,yes]),lambda *a:self.fail(),RescueSettings(input_tokens=150,context_window=300,answer_tokens=100),count)
  out=engine.run('Original',[Passage('a','keep'),Passage('b','too much')],decomposed_questions=['q1'])
  self.assertEqual(len(out['context']),2)
  self.assertTrue(any(e['kind']=='context_fit' for e in out['events']))
  self.assertEqual(len(json.loads(self.requests[0][-1]['content'])['context_all']),1)
  self.assertEqual(json.loads(self.requests[-1][-1]['content'])['completed_qa'],[])
  self.assertIn('Answer the question using supplied context',self.requests[-1][0]['content'])
if __name__=='__main__':unittest.main()
