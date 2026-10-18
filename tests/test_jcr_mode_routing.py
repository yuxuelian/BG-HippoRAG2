import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from hipporag import HippoRAG
from hipporag.utils.config_utils import BaseConfig
from hipporag.utils.misc_utils import QuerySolution
from hipporag.prompts.prompt_template_manager import PromptTemplateManager
import pytest

class LLM:
 def __init__(self):self.messages=[]
 def infer(self,m):self.messages.append(m);return 'Thought: evidence checked.\nAnswer: X',{'total_tokens':10},False

def shell(enabled=False):
 r=object.__new__(HippoRAG);r.global_config=SimpleNamespace(jcr_enabled=enabled,sequential_rescue_enabled=False,sef_enabled=False,qa_dense_top_k=0,qa_top_k=5,dataset='hotpotqa');r.qa_llm=LLM();r.prompt_template_manager=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'});return r

def test_disabled_native_upstream_prompt_and_parser():
 # Compare actual current native method to archived, unchanged upstream method.
 import ast,subprocess
 source=subprocess.check_output(['git','show','d5c8329:src/hipporag/HippoRAG.py'],text=True)
 tree=ast.parse(source);method=next(x for c in tree.body if isinstance(c,ast.ClassDef) and c.name=='HippoRAG' for x in c.body if isinstance(x,ast.FunctionDef) and x.name=='qa')
 module=importlib.import_module('hipporag.HippoRAG');scope=dict(vars(module));exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),'upstream-qa','exec'),scope)
 a=shell();b=shell()
 with patch('hipporag.jcr_adapter.run_jcr',side_effect=AssertionError('JCR must not run')):
  ra=a.qa([QuerySolution(question='q',docs=['text']*8)])
 rb=scope['qa'](b,[QuerySolution(question='q',docs=['text']*8)])
 assert a.qa_llm.messages==b.qa_llm.messages and ra[0][0].answer==rb[0][0].answer=='X'

def test_enabled_routes_only_jcr():
 r=shell(True);q=QuerySolution(question='q',docs=['text']*5)
 with patch('hipporag.jcr_adapter.run_jcr',return_value=(q,'trace',{'jcr':True})) as call:
  result=r.qa([q]);assert call.call_count==1 and result[2]==[{'jcr':True}] and not r.qa_llm.messages

def test_flags_conflict():
 with pytest.raises(ValueError):BaseConfig(jcr_enabled=True,sequential_rescue_enabled=True)
