import importlib.util
import sys
from pathlib import Path
import pytest
D=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr'
sys.path.insert(0,str(D))
spec=importlib.util.spec_from_file_location('new_analysis',D/'analysis.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def row(id,initial,final,em):return dict(id=id,initial_context_ids=initial,context_ids=final,gold_context_ids=['a','b'],em=em,semantic_score=em)
def test_sufficient_wrong_and_missing_bridge_are_separate():
 s=m.aggregate([row('1',['a','b'],['a','b'],0),row('2',['a'],['a','b'],1)])
 assert s['initial_fcr']==.5 and s['final_fcr']==1
 assert s['strata']['initial_complete']['wrong_rate']==1
 assert s['strata']['initial_incomplete']['bridge_completed']==1
 assert s['resources']['status']=='incomplete_usage'
def test_reject_empty_gold_and_duplicate():
 r=row('1',[],[],0)
 with pytest.raises(AssertionError):m.aggregate([r,r])
 r['gold_context_ids']=[]
 with pytest.raises(AssertionError):m.aggregate([r])
