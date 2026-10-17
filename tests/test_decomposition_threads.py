import importlib.util
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('decomposer',Path('experiment/experiment_script/ablation/ABL02-dsrr-only/decompose_questions.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Tests(unittest.TestCase):
 def setUp(self):m.STOP.clear()
 def test_existing_array_skips_without_call_or_sleep(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);out=root/'output';out.mkdir();row={'id':'x','question':'Original'}
   m.atomic(out/'items/hotpotqa/x.json',{**row,'decomposed_questions':['q1']})
   with patch.object(m,'OWNER',root),patch.object(m.time,'sleep') as sleep:
    result=m.process_dataset('hotpotqa',[row],SimpleNamespace(reuse_only=False,delay_seconds=1),out,{'chat_model':'deepseek-flash'},{},client_factory=lambda *a,**k:self.fail('no API'))
   self.assertEqual(result['skipped'],1);sleep.assert_not_called()
   self.assertIn('decomposed_questions',m.load(out/'items/hotpotqa/x.json'))
 def test_failed_response_retry_counts_attempt_uncertain_never_retried(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);plan=root/'plans/x.json';request={'messages':[]}
   with patch.object(m,'OWNER',root):
    first=m.reserve('hotpotqa','x',request,plan)
    m.atomic(first,{'status':'responded'})
    second=m.reserve('hotpotqa','x',request,plan)
    self.assertNotEqual(first,second)
    self.assertEqual(len(list((root/'external-call-ledger').glob('*.json'))),2)
    m.atomic(root/'DECOMPOSITION_RETRY_AUTHORIZATION.json',{'approved':True,'allow_uncertain_resend':True})
    third=m.reserve('hotpotqa','x',request,plan)
    self.assertNotEqual(second,third)
    self.assertEqual(len(list((root/'external-call-ledger').glob('*.json'))),3)
    self.assertTrue(list((root/'plan-attempt-history/hotpotqa/x').glob('*.json')))
 def test_actual_call_waits_one_second_and_repeat_is_skipped(self):
  class Client:
   def __init__(self,*a,**k):pass
   def __call__(self,*a):return '{"subquestions":["q1"]}',{'finish_reason':'stop'}
   def close(self):pass
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);out=root/'output';out.mkdir();row={'id':'x','question':'Original'}
   cfg={'chat_model':'deepseek-flash','api_base':'https://api.deepseek.com/v1','max_tokens':10000}
   with patch.object(m,'OWNER',root),patch.object(m.time,'sleep') as sleep:
    result=m.process_dataset('hotpotqa',[row],SimpleNamespace(reuse_only=False,delay_seconds=1),out,cfg,{},Client)
    self.assertEqual(result['new_calls'],1);sleep.assert_called_once_with(1)
    import json
    self.assertEqual(json.loads((out/'hotpotqa.jsonl').read_text())['decomposed_questions'],['q1'])
    result=m.process_dataset('hotpotqa',[row],SimpleNamespace(reuse_only=False,delay_seconds=1),out,cfg,{},lambda *a,**k:self.fail())
    self.assertEqual(result['skipped'],1)
if __name__=='__main__':unittest.main()
