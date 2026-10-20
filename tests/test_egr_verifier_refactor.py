from types import SimpleNamespace
from hipporag.egr_verifier import verify_answer
from hipporag.egr_adapter import run_egr
from unittest.mock import patch

def test_verifier_preserves_and_calls():
 events=[];calls=[]
 def judge(messages):
  calls.append(messages)
  return 'FinalAnswer: {"answer":"Ada","change_required":false,"violated_constraint":null,"evidence_quote":"Ada"}',{}
 r={'answer':'Ada','context':[SimpleNamespace(id='p1',text='Ada lives here')]}
 assert verify_answer('who',['who'],r,judge,events)['answer']=='Ada'
 assert len(calls)==1 and events[-1]['kind']=='answer_consistency_check'

def test_adapter_gate_bypass_no_chain():
 solution=SimpleNamespace(question='Who?',docs=['Ada']+['text']*4,answer=None)
 rag=SimpleNamespace(global_config=SimpleNamespace(dense_enabled=False),_native_qa=lambda _:([SimpleNamespace(answer='Ada')],['Answer: Ada'],[{}]))
 with patch('hipporag.egr_adapter.run_chain',side_effect=AssertionError('chain bypass expected')):
  result,_,meta=run_egr(rag,solution)
 assert result.answer=='Ada' and not meta['egr_chain_called']

def test_adapter_gate_routes_to_complete_chain():
 solution=SimpleNamespace(question='Who?',docs=['Ada']+['text']*4,answer=None)
 rag=SimpleNamespace(global_config=SimpleNamespace(dense_enabled=False),_native_qa=lambda _:([SimpleNamespace(answer='Missing')],['Answer: Missing'],[{}]))
 with patch('hipporag.egr_adapter.run_chain',return_value=(solution,'trace',{})) as call:
  _,_,meta=run_egr(rag,solution)
 assert call.call_count==1 and meta['egr_chain_called']
