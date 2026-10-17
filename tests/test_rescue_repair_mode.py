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
  engine=self.engine(iter([no,no,'Query: first',no,'Query: first','Query: second',yes,yes]),lambda q,r:queries.append(q) or [])
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(queries,['first','second']);self.assertEqual(out['rescue_rounds'],2)
  self.assertIn('retrieval_feedback',json.loads(self.requests[5][1]['content']))
 def test_read_retry_can_avoid_unnecessary_retrieval(self):
  no='Answer: Unknown\nAnswerable: no\nEvidence: none';yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  engine=self.engine(iter([no,yes,yes]),lambda *a:self.fail('no retrieval needed'))
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(out['rescue_rounds'],0);self.assertEqual(out['answer'],'A')
  self.assertTrue(any(e['kind']=='read_retry' for e in out['events']))
 def test_repeated_repair_is_bounded(self):
  no='Answer: Unknown\nAnswerable: no\nEvidence: none';yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  queries=[]
  engine=self.engine(iter([no,no,'Query: same',no,'Query: same','Query: same',yes]),lambda q,r:queries.append(q) or [])
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(queries,['same']);self.assertEqual(out['failure_reason'],'duplicate_seed');self.assertTrue(out['fallback'])
 def test_fallback_call_reserved(self):
  no='Answer: Unknown\nAnswerable: no\nEvidence: none';yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  engine=self.engine(iter([no,yes]),lambda *a:self.fail(),RescueSettings(max_calls=2))
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertTrue(out['fallback']);self.assertEqual(out['answer'],'A');self.assertEqual(len(out['calls']),2)
 def test_direct_first_returns_supported_direct_answer_without_chain(self):
  yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  engine=self.engine(iter([yes]),lambda *a:self.fail())
  engine.direct_first=True
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(out['answer'],'A');self.assertTrue(out['direct_answered']);self.assertEqual(len(out['calls']),1)
  self.assertTrue(any(e['kind']=='direct_first' for e in out['events']))
 def test_direct_first_only_chains_after_explicit_abstention(self):
  no='Answer: Unknown\nAnswerable: no\nEvidence: none';yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  engine=self.engine(iter([no,yes,yes]),lambda *a:self.fail())
  engine.direct_first=True
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(out['answer'],'A');self.assertFalse(out.get('direct_answered',False))
  self.assertTrue(any(e['kind']=='direct_first_abstention' for e in out['events']))
 def test_protocol_error_uses_one_original_question_fallback(self):
  bad='Answer: this is deliberately far too long ' + 'word '*45 + '\nAnswerable: yes\nEvidence: p1'
  yes='Answer: A\nAnswerable: yes\nEvidence: p1'
  engine=self.engine(iter([bad,yes]),lambda *a:self.fail())
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(out['answer'],'A');self.assertTrue(out['fallback']);self.assertIn('Invalid line response',out['failure_reason'])
  self.assertTrue(any(e['kind']=='protocol_stop' for e in out['events']))
 def test_direct_only_returns_unknown_after_explicit_abstention(self):
  no='Answer: Unknown\nAnswerable: no\nEvidence: none'
  engine=self.engine(iter([no]),lambda *a:self.fail())
  engine.direct_first=True;engine.direct_only=True
  out=engine.run('Original',[Passage('a','text')],decomposed_questions=['q1'])
  self.assertEqual(out['answer'],'Unknown');self.assertEqual(out['failure_reason'],'direct_abstention')
  self.assertEqual(len(out['calls']),1)
 def test_direct_first_requires_repair_mode(self):
  with self.assertRaises(ValueError):
   SequentialRescue(lambda *a:None,lambda *a:[],lambda *a:1,repair_mode=False,direct_first=True)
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
