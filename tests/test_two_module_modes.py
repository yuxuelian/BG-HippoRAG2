from hipporag.utils.config_utils import BaseConfig
from hipporag import HippoRAG
from hipporag.utils.misc_utils import QuerySolution
from hipporag.prompts.prompt_template_manager import PromptTemplateManager
from unittest.mock import patch
import pytest

class FakeLLM:
 def infer(self,m):self.messages=m;return 'Thought: test\nAnswer: X',{},False

def test_only_switches():
 c=BaseConfig();assert not c.egr_enabled and not c.dense_enabled and c.qa_top_k==5
 for old in ['sef_enabled','sequential_rescue_enabled','rescue_max_calls']:
  with pytest.raises(TypeError):BaseConfig(**{old:True})

def test_dense_requires_reranker():
 with pytest.raises(ValueError):BaseConfig(dense_enabled=True)

def test_combined_allowed():
 c=BaseConfig(egr_enabled=True,dense_enabled=True,qa_tokenizer_url='http://localhost/tokenize',egr_subqueries={'q':['s']},reranker_base_url='http://localhost/v1',reranker_model_name='r')
 assert c.egr_enabled and c.dense_enabled

def test_native_never_calls_extensions():
 r=object.__new__(HippoRAG);r.global_config=BaseConfig();r.qa_llm=FakeLLM();r.prompt_template_manager=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'})
 with patch.object(r,'_get_qa_passages',side_effect=AssertionError('extension')):
  q,_,_=r.qa([QuerySolution(question='q',docs=['a']*8)])
 assert q[0].answer=='X' and 'Thought:' in r.qa_llm.messages[-1]['content']
