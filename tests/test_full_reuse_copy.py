import importlib.util,json,sys,hashlib
from pathlib import Path
from types import SimpleNamespace
import pytest
D=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr';sys.path.insert(0,str(D))
s=importlib.util.spec_from_file_location('full_reuse_copy_test',D/'full_reuse.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def test_copy_hash_and_immutability(tmp_path,monkeypatch):
 monkeypatch.setattr(m,'OUTPUT',tmp_path)
 rows=[{'id':str(i),'question':f'q{i}'} for i in range(101)]
 prefix=tmp_path/'prefix.jsonl';full=tmp_path/'full.jsonl';prefix.write_text(''.join(json.dumps(r)+'\n' for r in rows[:100]));full.write_text(''.join(json.dumps(r)+'\n' for r in rows))
 smoke=tmp_path/'smoke';(smoke/'items').mkdir(parents=True)
 base={'dataset':'hotpotqa','arm':'egr','model_identity':'m','index_manifest_sha256':'index','prompt_hash':'prompt','config_hash':'config','comparability_key':'key','switches':{'dense_enabled':False,'egr_enabled':True},'status':'complete','completed':100,'runtime_sha256':m.digest(prefix),'failed_ids':[]}
 (smoke/'run-manifest.json').write_text(json.dumps(base));candidate=tmp_path/'candidate.json';candidate.write_text(json.dumps(base))
 for r in rows[:100]:m.item_path(smoke,r['id']).write_text(json.dumps({**r,'arm':'egr','answer':'unchanged'}))
 target=tmp_path/'copy';args=SimpleNamespace(smoke=smoke,full_manifest=candidate,prefix=prefix,full_runtime=full,output=target)
 m.audit(args,True);assert len(list((target/'items').glob('*.json')))==100
 for r in rows[:100]:assert m.digest(m.item_path(smoke,r['id']))==m.digest(m.item_path(target,r['id']))
 with pytest.raises(ValueError,match='exists'):m.audit(args,True)
