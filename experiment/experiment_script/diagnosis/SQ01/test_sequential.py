import unittest
from sequential import validate_plan,validate_step
from run_sequential import step_payload,GEN
class Tests(unittest.TestCase):
    def test_append_original(self):self.assertEqual(validate_plan({'subquestions':['Who is mentor?','Where was that person born?']},'Original?')[0][-1],'Original?')
    def test_duplicate_reject(self):self.assertFalse(validate_plan({'subquestions':['Q?','Q?']},'Original?')[0])
    def test_early_original_reject(self):self.assertFalse(validate_plan({'subquestions':['Q?','Original?']},'Original?')[0])
    def test_step_support(self):self.assertEqual(validate_step({'answerable':True,'answer':'Arin','evidence_ids':['p']},['p']),'valid')
    def test_unknown_evidence(self):self.assertEqual(validate_step({'answerable':True,'answer':'Arin','evidence_ids':['bad']},['p']),'invalid_evidence_ids')
    def test_unanswerable(self):self.assertEqual(validate_step({'answerable':False,'answer':None,'evidence_ids':[]},['p']),'unanswerable')
    def test_history_context_current(self):
        hist=[{'question':'Q1','answer':'Arin','evidence_ids':['p']}];p=step_payload('Original','Q2',hist,['p'],{'p':'Full original text'})
        import json
        d=json.loads(p['messages'][1]['content']);self.assertEqual(d['completed_qa'],hist);self.assertEqual(d['context_all'][0]['text'],'Full original text');self.assertEqual(d['current_question'],'Q2');self.assertFalse(p['enable_thinking']);self.assertFalse(p['chat_template_kwargs']['enable_thinking'])
if __name__=='__main__':unittest.main()
