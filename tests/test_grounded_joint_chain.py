import json
import pytest
from hipporag.evidence import Passage
from hipporag.egr_chain import EvidenceChainRepairRunner,parse_joint_chain_response

def result(status='answered'):
 step={'status':'supported','answer':'Ada','evidence_ids':['p1'],'evidence_quotes':['p1s1']}
 if status!='answered':step={'status':'missing','answer':None,'evidence_ids':[],'evidence_quotes':[]}
 bp=None if status=='answered' else {'step_id':1,'reason':'missing','known_fact':'','missing_fact':'director','retrieval_seed':'film X director identity biography original production credits related work'}
 return '\n'.join(['Step 1: '+json.dumps(step),'Status: '+json.dumps(status),'Breakpoint: '+json.dumps(bp),'FinalEvidence: '+json.dumps(['p1'] if status=='answered' else []),'FinalAnswer: '+json.dumps('Ada' if status=='answered' else None)])
def initial():return [Passage(str(i),'X directed by Ada' if i==0 else 'text') for i in range(5)]
def test_schema_accepts_quote_field():assert parse_joint_chain_response(result(),1,{'p1'})['status']=='answered'
def test_exact_quote_and_final_answer():
 r=EvidenceChainRepairRunner(lambda _: (result(),{}),lambda *_:pytest.fail()).run('q',['s'],initial())
 assert r['answer']=='Ada' and r['judgments']==1

def test_dense_merged_context_keeps_all_passages():
 ps=initial()+[Passage('dense-1','additional bridge fact')]
 r=EvidenceChainRepairRunner(lambda _:(result(),{}),lambda *_:pytest.fail()).run('q',['s'],ps)
 assert r['answer']=='Ada' and [p.id for p in r['context']]==[p.id for p in ps]

def test_three_unseen_contexts():
 calls=[]
 def judge(_):calls.append(1);return (result('need_retrieval') if len(calls)==1 else result()),{}
 def retrieve(seed,k,round,existing):assert k==3 and len(existing)==5;return [Passage(str(i),'new') for i in range(5,8)]
 r=EvidenceChainRepairRunner(judge,retrieve).run('q',['s'],initial());assert len(r['context'])==8

def test_explicit_experiment_bridge_budget():
 calls=[]
 def judge(_):calls.append(1);return (result('need_retrieval') if len(calls)==1 else result()),{}
 def retrieve(seed,k,round,existing):
  assert k==1
  return [Passage('extra','new')]
 r=EvidenceChainRepairRunner(judge,retrieve,retrieval_top_k=1,budget_offset=1).run('q',['s'],initial())
 assert r['answer']=='Ada' and len(r['context'])==6

def test_nonliteral_quote_rejected():
 raw=result().replace('p1s1','p999s1')
 r=EvidenceChainRepairRunner(lambda _:(raw,{}),lambda *_:[]).run('q',['s'],initial());assert r['status']=='protocol_error'

def test_whitespace_equivalent_quote():
 ps=initial();ps[0]=Passage('0','X  directed  by Ada')
 r=EvidenceChainRepairRunner(lambda _:(result(),{}),lambda *_:[]).run('q',['s'],ps)
 assert r['status']=='answered'

def test_retrieval_exhaustion_is_terminal_not_crash():
 from hipporag.evidence import RetrievalExhausted
 calls=[]
 def judge(_):
  calls.append(1)
  return (result('need_retrieval') if len(calls)==1 else result()),{}
 def retrieve(*a,**kw):raise RetrievalExhausted('no unseen passages')
 r=EvidenceChainRepairRunner(judge,retrieve).run('q',['s'],initial())
 assert r['answer']=='Unknown' and r['status']=='retrieval_exhausted' and r['rescue_rounds']==0

def test_context_budget_exceeded_is_terminal_not_crash():
 from hipporag.evidence import ContextBudgetExceeded
 def judge(_):raise ContextBudgetExceeded('too long')
 r=EvidenceChainRepairRunner(judge,lambda *a,**kw:pytest.fail('no retrieval')).run('q',['s'],initial())
 assert r['status']=='context_budget_exceeded' and r['answer']=='Unknown'
