import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr'))
from controls import egr_control
from hipporag.evidence import Passage
import hipporag.egr_adapter as adapter
from hipporag.egr_gate import decide

def test_force_gate_restored():
 original=adapter.EvidenceChainRepairRunner
 import hipporag.egr_gate as gates
 assert not gates.decide('Who?','Ada',['Ada']*5).route_to_repair
 with egr_control(disable_gate=True):assert gates.decide('Who?','Ada',['Ada']*5).route_to_repair
 assert adapter.EvidenceChainRepairRunner is original
 assert not gates.decide('Who?','Ada',['Ada']*5).route_to_repair

def test_no_retrieval_stops_with_unknown():
 raw='Step 1: {"status":"missing","answer":null,"evidence_ids":[],"evidence_quotes":[]}\nStatus: "need_retrieval"\nBreakpoint: {"step_id":1,"reason":"missing","known_fact":"","missing_fact":"director","retrieval_seed":"film director"}\nFinalEvidence: []\nFinalAnswer: null'
 def forbidden(*a):raise AssertionError('retrieval forbidden')
 with egr_control(no_retrieval=True):
  r=adapter.EvidenceChainRepairRunner(lambda _:(raw,{}),forbidden).run('q',['s'],[Passage(str(i),'text') for i in range(5)])
 assert r['answer']=='Unknown' and r['status']=='unresolved' and r['rescue_rounds']==0
