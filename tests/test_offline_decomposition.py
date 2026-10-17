import json
from pathlib import Path
import tempfile
import unittest
from hipporag.offline_decomposition import load_runtime_questions,answer_offline,validate_decomposition

class Tests(unittest.TestCase):
    def test_projection_has_no_gold_and_requires_array(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'q.jsonl'
            row={'id':'x','question':'Original','answers':['secret'],'contexts':[{'gold':'secret'}],'decomposed_questions':['q1','Where was that person born?']}
            path.write_text(json.dumps(row)+'\n')
            items=load_runtime_questions(path)
            self.assertEqual(set(items[0]),{'id','question','decomposed_questions'})
            del row['decomposed_questions'];path.write_text(json.dumps(row)+'\n')
            with self.assertRaises(ValueError):load_runtime_questions(path)
            self.assertIsNone(load_runtime_questions(path,allow_missing=True)[0]['decomposed_questions'])
    def test_no_live_fallback_for_missing_array(self):
        class Forbidden:
            def run(self,*args,**kwargs):raise AssertionError('must not run')
        with self.assertRaises(ValueError):answer_offline(Forbidden(),{'question':'Original'},[])
    def test_validation(self):
        self.assertTrue(validate_decomposition(['q1'],'Original'))
        self.assertFalse(validate_decomposition(['Original'],'Original'))
        self.assertFalse(validate_decomposition(['q1','q1'],'Original'))
        self.assertFalse(validate_decomposition([],'Original'))
if __name__=='__main__':unittest.main()
