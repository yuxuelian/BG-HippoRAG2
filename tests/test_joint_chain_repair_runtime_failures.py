import json
from hipporag.joint_chain_repair import JointChainRepairRunner
from hipporag.qa_rescue import Passage

def test_invalid_after_one_recovery_is_visible_failure():
 calls=[]
 def judge(messages):calls.append(messages);return 'bad output',{'total_tokens':10}
 events=[]
 r=JointChainRepairRunner(judge,lambda *_:[],events.append).run('q',['s'],[Passage(str(i),'text') for i in range(5)])
 assert len(calls)==2 and r['status']=='protocol_error' and r['answer']=='Unknown'
 assert any(e['kind']=='protocol_failure' for e in events)

def test_final_answer_must_be_last():
 from hipporag.joint_chain_repair import parse_joint_chain_response,JointProtocolError
 import pytest
 raw='Step 1: {"status":"supported","answer":"x","evidence_ids":["p1"]}\nFinalAnswer: "x"\nStatus: "answered"\nBreakpoint: null\nFinalEvidence: ["p1"]'
 with pytest.raises(JointProtocolError):parse_joint_chain_response(raw,1,{'p1'})
