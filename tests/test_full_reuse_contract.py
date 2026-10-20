import importlib.util,json,sys
from pathlib import Path
from types import SimpleNamespace
import pytest
D=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr';sys.path.insert(0,str(D))
s=importlib.util.spec_from_file_location('full_reuse_test',D/'full_reuse.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def test_prepare_checks_prefix_and_gold_projection(tmp_path,monkeypatch):
 monkeypatch.setattr(m,'OUTPUT',tmp_path)
 source=tmp_path/'all.jsonl';prefix=tmp_path/'prefix.jsonl';out=tmp_path/'full.jsonl'
 rows=[{'id':str(i),'question':f'q{i}'} for i in range(101)]
 source.write_text(''.join(json.dumps({**r,'answers':['gold']})+'\n' for r in rows));prefix.write_text(''.join(json.dumps(r)+'\n' for r in rows[:100]))
 m.prepare(SimpleNamespace(source=source,prefix=prefix,output=out))
 assert len(out.read_text().splitlines())==101 and all(set(json.loads(l))=={'id','question'} for l in out.read_text().splitlines())
 rows[1]['question']='changed';source.write_text(''.join(json.dumps(r)+'\n' for r in rows))
 with pytest.raises(ValueError,match='prefix'):m.prepare(SimpleNamespace(source=source,prefix=prefix,output=tmp_path/'bad.jsonl'))
def test_compare_rejects_model_drift_before_copy(tmp_path):
 smoke=tmp_path/'smoke';smoke.mkdir();(smoke/'run-manifest.json').write_text(json.dumps({'dataset':'hotpotqa','model_identity':'a'}))
 full=tmp_path/'full.json';full.write_text(json.dumps({'dataset':'hotpotqa','model_identity':'b'}))
 a=SimpleNamespace(smoke=smoke,full_manifest=full)
 with pytest.raises(ValueError,match='model_identity'):m.audit(a)
