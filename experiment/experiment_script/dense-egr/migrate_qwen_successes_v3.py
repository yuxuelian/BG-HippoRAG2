"""Migrate compatible successful v2 records to v3; new third recovery never applied to them.
No model calls; preserve original bytes in v2; record per-file source hashes.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('qcontrol',HERE/'qwen_decomposer_control.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
old=m.OWNER.with_name('qwen-decomposer-control-20261023-v2')
records=[]
for ds in ['hotpotqa','two_wiki','musique']:
    rows=m.prepare(ds)
    cfg=m.read(m.SEALED/ds/'runs/egr/run-manifest.json')
    paths=[HERE/'qwen_decomposer_control.py']+[m.ROOT/'src/hipporag'/f for f in ['egr_adapter.py','egr_chain.py','egr_verifier.py','egr_gate.py']]
    identity=dict(dataset=ds,prompt=m.PROMPT.template,endpoint=cfg['endpoint'],model=m.MODEL,
                  source_sha256={str(p):m.sha(p) for p in paths},runtime_hash=m.digest(rows),
                  index_manifest_sha256=m.sha(cfg['index_manifest']),config=cfg['base_config'],
                  decomposition=dict(temperature=0,max_tokens=1024,thinking=False,retries=0,protocol_recovery=2))
    contract=m.digest(identity)
    # Reuse only success records, never missing/failed decomposition.
    for stage,n in [('smoke-1',1),('smoke-100',100),('full',1000)]:
        for r in rows[:n]:
            name=hashlib.sha256(r['id'].encode()).hexdigest()+'.json'
            ps=old/ds/stage/'plans'/name
            if ps.exists():
                p=m.read(ps)
                assert p['status']=='success' and 1<=len(p['decomposed_questions'])<=4 and p.get('calls',1)<=2
                assert all(a['request'][0]['role']=='user' for a in p.get('attempts',[]))
                target=m.OWNER/ds/stage/'plans'/name
                p.update(contract=contract,migrated_from=dict(path=str(ps),sha256=m.sha(ps),reason='same primary prompt and first recovery; third recovery not used'))
                m.atomic(target,p)
                records.append(dict(source=str(ps),source_sha256=m.sha(ps),target=str(target),target_sha256=m.sha(target)))
                xs=old/ds/stage/'items'/name
                if xs.exists():
                    x=m.read(xs);assert x['status']=='success'
                    x.update(contract=contract,plan_sha256=m.sha(target),migrated_from=dict(path=str(xs),sha256=m.sha(xs)))
                    xt=m.OWNER/ds/stage/'items'/name;m.atomic(xt,x)
                    records.append(dict(source=str(xs),source_sha256=m.sha(xs),target=str(xt),target_sha256=m.sha(xt)))
m.atomic(m.OWNER/'migration-audit.json',dict(model_calls=0,files=records,n=len(records),reason='v3 extends protocol recovery only; all migrated successes use unchanged first two requests'))
print('migrated',len(records),'files; model calls0')
