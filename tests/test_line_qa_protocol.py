import unittest
from hipporag.line_qa_protocol import parse_answer,parse_seed,LineProtocolError
from hipporag.qa_rescue import SequentialRescue,Passage,ProtocolError

class Tests(unittest.TestCase):
 def test_negative_is_answer_not_abstention(self):
  self.assertEqual(parse_answer('Answer: No\nAnswerable: yes\nEvidence: a')['answer'],'No')
  self.assertIsNone(parse_answer('Answer: Unknown\nAnswerable: no\nEvidence: none')['answer'])
 def test_malformed_rejected(self):
  for raw in ('{"answer":"A"}', 'Answer: A\nAnswer: A\nEvidence: a',
              'Answer: A\nAnswerable: yes\nEvidence: none',
              'Answer: A\nAnswerable: yes\nEvidence: a\nExplanation: extra',
              'Answer: <think>A\nAnswerable: yes\nEvidence: a'):
   with self.subTest(raw=raw),self.assertRaises(LineProtocolError):parse_answer(raw)
 def test_abstention_discards_explanation(self):
  result=parse_answer('Answer: Unsupported premise explanation\nAnswerable: no\nEvidence: none')
  self.assertIsNone(result['answer']);self.assertFalse(result['answerable'])
 def test_seed(self):
  self.assertEqual(parse_seed('Query: Alpha birthplace'),{'query_seed':'Alpha birthplace'})
 def test_full_offline_chain_no_json_schema(self):
  outputs=iter(['Answer: Unknown\nAnswerable: no\nEvidence: none',
                'Query: Alpha birthplace','Answer: Paris\nAnswerable: yes\nEvidence: p2',
                'Answer: Paris\nAnswerable: yes\nEvidence: p2'])
  requests=[]
  def llm(messages,schema,budget):
   self.assertIsNone(schema);requests.append(messages)
   return next(outputs),{'finish_reason':'stop','prompt_tokens':10,'completion_tokens':5,'total_tokens':15}
  out=SequentialRescue(llm,lambda *a:[Passage('b','Alpha born Paris')],lambda m:10,output_protocol='lines_v1').run('Original',[Passage('a','old')],decomposed_questions=['Where was Alpha born?'])
  self.assertEqual(out['answer'],'Paris');self.assertEqual(out['rescue_rounds'],1)
  self.assertTrue(all('Return JSON' not in x[0]['content'] for x in requests))
 def test_unknown_citation_still_rejected(self):
  def llm(*args):return 'Answer: A\nAnswerable: yes\nEvidence: invented',{'finish_reason':'stop','prompt_tokens':1,'completion_tokens':1,'total_tokens':2}
  with self.assertRaisesRegex(ProtocolError,'citation label'):
   SequentialRescue(llm,lambda *a:[],lambda m:10,output_protocol='lines_v1').run('Original',[Passage('a','text')],decomposed_questions=['q1'])
 def test_truncation_not_accepted(self):
  def llm(*args):return 'Answer: A\nAnswerable: yes\nEvidence: a',{'finish_reason':'length','prompt_tokens':1,'completion_tokens':1,'total_tokens':2}
  with self.assertRaisesRegex(ProtocolError,'finish normally'):
   SequentialRescue(llm,lambda *a:[],lambda m:10,output_protocol='lines_v1').run('Original',[Passage('a','text')],decomposed_questions=['q1'])
if __name__=='__main__':unittest.main()
