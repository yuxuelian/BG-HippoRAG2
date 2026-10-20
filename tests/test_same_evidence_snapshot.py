import importlib.util,json,hashlib,sys
from pathlib import Path
import pytest
D=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr';sys.path.insert(0,str(D))
s=importlib.util.spec_from_file_location('same_evidence_test',D/'same_evidence.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def setup(tmp):
 runtime=tmp/'runtime.jsonl'; rows=[{'id':str(i),'question':f'q{i}'} for i in range(100)];runtime.write_text(''.join(json.dumps(r)+'\n' for r in rows))
 root=tmp/'base';(root/'items').mkdir(parents=True)
 for r in rows:
  x={**r,'arm':'native5','initial_context_ids':[str(i) for i in range(5)],'context_ids':[str(i) for i in range(5)],'answer':'a','raw':'Answer: a','metadata':{'prompt_tokens':1,'completion_tokens':1}}
  m.item_path(root,r['id']).write_text(json.dumps(x))
 manifest={'status':'complete','completed':100,'failed_ids':[],'switches':{'dense_enabled':False,'egr_enabled':False},'runtime_sha256':m.digest(runtime),'ordered_ids':[r['id'] for r in rows],'gold_exposed_to_models':False}
 (root/'run-manifest.json').write_text(json.dumps(manifest));return root,runtime,rows
def test_audit_accepts_exact_and_rejects_identity_drift(tmp_path):
 root,runtime,rows=setup(tmp_path);assert len(m.baseline_records(root,runtime)[1])==100
 p=m.item_path(root,'0');x=json.loads(p.read_text());x['context_ids']=['x']*5;p.write_text(json.dumps(x))
 with pytest.raises(ValueError,match='final evidence'):m.baseline_records(root,runtime)
def test_extra_runtime_fields_fail_closed(tmp_path):
 root,runtime,rows=setup(tmp_path);rows[0]['answers']=['secret'];runtime.write_text(''.join(json.dumps(r)+'\n' for r in rows))
 with pytest.raises(ValueError,match='question only'):m.baseline_records(root,runtime)
