import json
import pytest
from hipporag.joint_chain_repair import JointChainRepairRunner,parse_joint_chain_response,JointProtocolError
from hipporag.qa_rescue import Passage

def response(n,ok=False,seed='find missing fact'):
 return {'status':'answered' if ok else 'need_retrieval','steps':[{'step_id':i+1,'status':'supported' if ok else ('missing' if i==0 else 'blocked'),'answer':'X' if ok else None,'evidence_ids':['p1'] if ok else []} for i in range(n)],'final_answer':'X' if ok else None,'final_evidence_ids':['p1'] if ok else [],'breakpoint':None if ok else {'step_id':1,'reason':'missing','missing_fact':'fact','retrieval_seed':seed}}
def initial():return [Passage(str(i),'text'+str(i)) for i in range(5)]
def test_success_single_call():
 seen=[]
 def judge(m):seen.append(m);return json.dumps(response(2,True)),{}
 r=JointChainRepairRunner(judge,lambda *_:pytest.fail('retrieval')).run('q',['s1','s2'],initial())
 assert r['judgments']==1 and r['answer']=='X' and seen[0][0]['role']=='user'
@pytest.mark.parametrize('n',[1,2,3,4])
def test_budget(n):
 calls=[];retr=[]
 def judge(m):calls.append(m);return json.dumps(response(n,seed='seed '+str(len(calls)))),{}
 def retrieve(s,k,i):retr.append(k);return [Passage('extra'+str(i),'e')]
 r=JointChainRepairRunner(judge,retrieve).run('q',[str(i) for i in range(n)],initial())
 assert r['status']=='budget_exhausted' and len(calls)==n+3 and retr==[3]*(n+2) and len(r['context'])==5+n+2

def test_duplicate_seed_no_second_retrieval():
 r=JointChainRepairRunner(lambda m:(json.dumps(response(1)),{}),lambda *_:[]).run('q',['s'],initial())
 assert r['status']=='duplicate_seed' and r['rescue_rounds']==1

def test_invalid_citation():
 v=response(1,True);v['steps'][0]['evidence_ids']=['gold']
 with pytest.raises(JointProtocolError):parse_joint_chain_response(json.dumps(v),1,{'p1'})

def test_blocked_breakpoint():
 v=response(2);v['breakpoint']['step_id']=2
 with pytest.raises(JointProtocolError):parse_joint_chain_response(json.dumps(v),2,{'p1'})

def test_invalid_input_no_call():
 with pytest.raises(ValueError):JointChainRepairRunner(lambda _:pytest.fail(),lambda *_:[]).run('q',[],initial())
