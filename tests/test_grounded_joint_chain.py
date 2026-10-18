import json
import pytest
from hipporag.qa_rescue import Passage
from hipporag.joint_chain_repair_grounded import GroundedJointChainRepairRunner,parse_joint_chain_response

def result(status='answered'):
 step={'status':'supported','answer':'Ada','evidence_ids':['p1'],'evidence_quotes':[{'id':'p1','quote':'X directed by Ada'}]}
 if status!='answered':step={'status':'missing','answer':None,'evidence_ids':[],'evidence_quotes':[]}
 bp=None if status=='answered' else {'step_id':1,'reason':'missing','known_fact':'','missing_fact':'director','retrieval_seed':'film X director identity biography original production credits related work'}
 return '\n'.join(['Step 1: '+json.dumps(step),'Status: '+json.dumps(status),'Breakpoint: '+json.dumps(bp),'FinalEvidence: '+json.dumps(['p1'] if status=='answered' else []),'FinalAnswer: '+json.dumps('Ada' if status=='answered' else None)])
def initial():return [Passage(str(i),'X directed by Ada' if i==0 else 'text') for i in range(5)]
def test_schema_accepts_quote_field():assert parse_joint_chain_response(result(),1,{'p1'})['status']=='answered'
def test_exact_quote_and_final_answer():
 r=GroundedJointChainRepairRunner(lambda _: (result(),{}),lambda *_:pytest.fail()).run('q',['s'],initial())
 assert r['answer']=='Ada' and r['judgments']==1

def test_three_unseen_contexts():
 calls=[]
 def judge(_):calls.append(1);return (result('need_retrieval') if len(calls)==1 else result()),{}
 def retrieve(seed,k,round,existing):assert k==3 and len(existing)==5;return [Passage(str(i),'new') for i in range(5,8)]
 r=GroundedJointChainRepairRunner(judge,retrieve).run('q',['s'],initial());assert len(r['context'])==8

def test_nonliteral_quote_rejected():
 raw=result().replace('X directed by Ada','invented quote')
 r=GroundedJointChainRepairRunner(lambda _:(raw,{}),lambda *_:[]).run('q',['s'],initial());assert r['status']=='protocol_error'

def test_whitespace_equivalent_quote():
 ps=initial();ps[0]=Passage('0','X  directed  by Ada')
 r=GroundedJointChainRepairRunner(lambda _:(result(),{}),lambda *_:[]).run('q',['s'],ps)
 assert r['status']=='answered'
