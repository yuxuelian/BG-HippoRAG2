import importlib.util,json,sys
from pathlib import Path
from types import SimpleNamespace
import pytest
D=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr';sys.path.insert(0,str(D))
s=importlib.util.spec_from_file_location('prepare_full_test',D/'prepare_full_manifest.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def test_full_manifest_requires_identical_prefix(tmp_path,monkeypatch):
 monkeypatch.setattr(m,'OUTPUT',tmp_path);monkeypatch.setattr(m.subprocess,'check_output',lambda *a,**k:'tree\n')
 smoke_runtime=tmp_path/'smoke.jsonl';prefix=[{'id':str(i),'question':f'q{i}'} for i in range(100)];smoke_runtime.write_text(''.join(json.dumps(x)+'\n' for x in prefix))
 sm={'runtime':str(smoke_runtime),'comparability_key':'key','model_identity':'m','src_tree':'tree','gold_exposed_to_models':False};sp=tmp_path/'sm.json';sp.write_text(json.dumps(sm))
 full=tmp_path/'full.jsonl';full.write_text(''.join(json.dumps(x)+'\n' for x in prefix+[{'id':'100','question':'q100'}]))
 out=tmp_path/'out.json';m.main.__globals__['argparse'].ArgumentParser
 # invoke helper through monkeypatched argv
 monkeypatch.setattr(sys,'argv',['x','--smoke-manifest',str(sp),'--full-runtime',str(full),'--output',str(out)])
 m.main();x=json.loads(out.read_text());assert x['full_count']==101 and x['runtime_sha256']==m.sha(full)
 bad=tmp_path/'bad.jsonl';bad.write_text(''.join(json.dumps({**x,'question':'different'} if x['id']=='0' else x)+'\n' for x in prefix+[{'id':'100','question':'q100'}]))
 monkeypatch.setattr(sys,'argv',['x','--smoke-manifest',str(sp),'--full-runtime',str(bad),'--output',str(tmp_path/'badout.json')])
 with pytest.raises(ValueError,match='prefix'):m.main()
