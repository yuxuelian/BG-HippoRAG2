"""End-to-end scheduler gates with no model, index or network."""
import importlib.util,json,sys,hashlib
from pathlib import Path
from types import SimpleNamespace
import pytest
D=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr'
sys.path.insert(0,str(D))
spec=importlib.util.spec_from_file_location('dense_runtime_test',D/'runtime.py');r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)

def test_fixed_gates_copy_and_no_overwrite(tmp_path,monkeypatch):
 runtime=tmp_path/'runtime.jsonl';runtime.write_text(''.join(json.dumps({'id':str(i),'question':'question '+str(i)})+'\n' for i in range(102)))
 seal=tmp_path/'seal.json';seal.write_text('{}')
 class LLM:
  def infer(self,*a,**kw):return 'Ada',{'prompt_tokens':2,'completion_tokens':1},False
 class Fake:
  def __init__(self):self.qa_llm=LLM();self.global_config=SimpleNamespace(qa_top_k=5,dense_enabled=False,egr_enabled=False)
  def retrieve(self,qs):return [SimpleNamespace(question=qs[0],docs=['Ada','B','C','D','E','not-in-QA'])]
  def qa(self,sols):
   text,usage,hit=self.qa_llm.infer([]);sols[0].answer=text;sols[0].qa_trace=None
   return sols,[text],[usage]
  def close(self):pass
 calls=[]
 def create(**kw):calls.append(kw);return Fake(),{'index_readonly':True,'model_verified':True,'single_index':True}
 monkeypatch.setitem(sys.modules,'dense_fake_site',SimpleNamespace(create=create))
 monkeypatch.setattr(r,'OUTPUT',tmp_path/'outputs');monkeypatch.setattr(r.subprocess,'check_output',lambda *a,**kw:'freeze\n')
 cfg={'dataset':'hotpotqa','runtime':str(runtime),'factory':'dense_fake_site:create','index_manifest':str(seal),'index_manifest_sha256':r.sha(seal),'source_commit':'freeze','model_identity':'fake','endpoint':'http://127.0.0.1:1/v1','prompt_hash':'p','config_hash':'c','comparability_key':'key','baseline_snapshot':'unused-for-native','call_bound':102,'retrieval_call_bound':102}
 manifest=tmp_path/'site.json';manifest.write_text(json.dumps(cfg))
 def run(stage,approval=None):
  argv=['runtime.py','--manifest',str(manifest),'--arm','native5','--run-id','test','--stage',stage]
  if approval:argv+=['--approval',str(approval)]
  monkeypatch.setattr(sys,'argv',argv);r.main()
 with pytest.raises(FileNotFoundError):run('smoke-100')
 run('smoke-1');run('smoke-100')
 audit=tmp_path/'outputs/test/hotpotqa/native5/smoke-100/run-manifest.json';approval=tmp_path/'approval.json';approval.write_text(json.dumps({'approved':True,'audit_sha256':r.sha(audit),'arm':'native5'}))
 run('full',approval)
 full=audit.parent.parent/'full';m=json.loads((full/'run-manifest.json').read_text());assert m['completed']==102 and m['reused']==100 and m['qa_usage']['attempted']==2
 name=hashlib.sha256(b'0').hexdigest()+'.json';assert r.sha(full/'items'/name)==r.sha(audit.parent/'items'/name)
 assert len(json.loads((full/'items'/name).read_text())['context_ids'])==5
 with pytest.raises(AssertionError,match='overwrite'):run('full',approval)
 assert len(calls)==3
