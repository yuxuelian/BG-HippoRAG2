"""Offline end-to-end test of the full-reuse chain: project -> verify -> copy -> score.

No model is called. The synthetic run has 103 questions so that the immutable
first-100 prefix and the extra suffix are both exercised.
"""
import importlib.util,json,sys,hashlib
from pathlib import Path
from types import SimpleNamespace
import pytest

D=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dense-egr'
sys.path.insert(0,str(D))
def load(name):
    s=importlib.util.spec_from_file_location(name,D/(name+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
fr=load('full_reuse');sg=load('score_generic')

def test_projection_verify_copy_score(tmp_path,monkeypatch):
    monkeypatch.setattr(fr,'OUTPUT',tmp_path);monkeypatch.setattr(sg,'OUTPUT',tmp_path)
    rows=[{'id':str(i),'question':f'q{i}'} for i in range(103)]
    source=tmp_path/'source.jsonl';prefix=tmp_path/'prefix.jsonl';full=tmp_path/'full.jsonl'
    source.write_text(''.join(json.dumps({**r,'answers':['gold']})+'\n' for r in rows))
    prefix.write_text(''.join(json.dumps(r)+'\n' for r in rows[:100]))
    fr.prepare(SimpleNamespace(source=source,prefix=prefix,output=full))
    assert all(set(json.loads(l))=={'id','question'} for l in full.read_text().splitlines())

    smoke=tmp_path/'run'/('cond');smoke.mkdir(parents=True);(smoke/'items').mkdir()
    item=lambda r:{**r,'arm':'native5','answer':'gold','initial_context_ids':[f'chunk-{k}' for k in range(5)],'context_ids':[f'chunk-{k}' for k in range(5)],
                   'metadata':{'prompt_tokens':1,'completion_tokens':1},'raw':'Answer: gold','elapsed_seconds':0.5}
    for r in rows[:100]:(smoke/'items'/(hashlib.sha256(r['id'].encode()).hexdigest()+'.json')).write_text(json.dumps(item(r)))
    base={'dataset':'hotpotqa','arm':'native5','model_identity':'m','index_manifest_sha256':'i','prompt_hash':'p','config_hash':'c',
          'comparability_key':'k','switches':{'dense_enabled':False,'egr_enabled':False},'status':'complete','completed':100,
          'runtime_sha256':fr.digest(prefix),'failed_ids':[],'ordered_ids':[r['id'] for r in rows[:100]],'gold_exposed_to_models':False}
    (smoke/'run-manifest.json').write_text(json.dumps(base))
    target=tmp_path/'fullrun';args=SimpleNamespace(smoke=smoke,full_manifest=tmp_path/'fm.json',prefix=prefix,full_runtime=full,output=target)
    (tmp_path/'fm.json').write_text(json.dumps(base))
    fr.audit(args,True)
    assert len(list((target/'items').glob('*.json')))==100
    for r in rows[:100]:
        assert fr.digest(fr.item_path(smoke,r['id']))==fr.digest(fr.item_path(target,r['id']))
    # A full run writes the suffix and its own manifest; simulate that end state.
    for r in rows[100:]:
        (target/'items'/(hashlib.sha256(r['id'].encode()).hexdigest()+'.json')).write_text(json.dumps(item(r)))
    full_manifest=dict(base);full_manifest.update(stage='full',completed=103,reused=100,runtime_sha256=fr.digest(full),qa_usage={'attempted':103,'completed':103,'errors':0,'prompt_tokens':103,'completion_tokens':103},retrieval_usage={'attempted':0,'completed':0,'errors':0,'prompt_tokens':0,'completion_tokens':0},
        ordered_ids=[r['id'] for r in rows])
    (target/'run-manifest.json').write_text(json.dumps(full_manifest))
    # scoring the copied prefix against matching gold must work with the generic evaluator
    gold=tmp_path/'gold.jsonl'
    gold.write_text(''.join(json.dumps({'id':r['id'],'question':r['question'],'answers':['gold'],
        'gold_evidence':{'evidence':[{'title':'t','text':'x'}]}}) + '\n' for r in rows))
    sg.main.__name__
    monkeypatch.setattr(sys,'argv',['score_generic.py','--run',str(target),'--gold',str(gold),'--name','e2e','--count','103'])
    sg.main()
    out=tmp_path/'scored'/('e2e')/'hotpotqa'/'native5'
    assert (out/'summary.json').is_file()
    summary=json.loads((out/'summary.json').read_text())
    assert summary['n']==103 and summary['em']==1.0
