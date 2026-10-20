import importlib.util
from pathlib import Path
import pytest
p=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr/budget.py'
s=importlib.util.spec_from_file_location('dense_budget',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Fake:
 def infer(self,*a,**kw):return 'answer',{'prompt_tokens':3,'completion_tokens':2},False
def test_stop_before_overbudget():
 g=m.BudgetedLLM(Fake(),1);g.infer([])
 with pytest.raises(RuntimeError,match='exhausted'):g.infer([])
 assert g.report()['attempted']==1 and g.report()['prompt_tokens']==3
def test_missing_usage_fails_not_zero():
 class Missing:
  def infer(self,*a,**kw):return 'a',{},False
 g=m.BudgetedLLM(Missing(),1)
 with pytest.raises(RuntimeError,match='usage'):g.infer([])
 assert g.report()['errors']==1 and g.report()['completed']==0
