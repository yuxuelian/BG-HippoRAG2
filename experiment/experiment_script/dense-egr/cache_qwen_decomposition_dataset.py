"""Explicitly authorized dataset enrichment: preserve legacy plans and all other fields.
Use only after a runtime stage exits. Never feeds Gold to the decomposer.
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OWNER = ROOT / 'experiment/experiment_results/dense-egr/qwen-decomposer-control-20261023-v3'
FIELD = 'qwen_decomposition_cache'


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def enrich(rows, plans, manifest, stage):
    by_id = {p['id']: (path, p) for path, p in plans}
    assert len(by_id) == len(plans)
    result=[]
    for row in rows:
        new=dict(row)
        if row['id'] in by_id:
            path, p=by_id[row['id']]
            assert p['status']=='success' and p['contract']==manifest['contract']
            assert p['question']==row['question']
            assert 1 <= len(p['decomposed_questions']) <= 4
            assert len(set(p['decomposed_questions']))==len(p['decomposed_questions'])
            identity=manifest['identity']
            cache=dict(id=row['id'],question=row['question'],decomposed_questions=p['decomposed_questions'],
                decomposition_metadata=dict(model=p['model'],endpoint=identity['endpoint'],
                    prompt_version='qwen-question-only-plain-labels-v3',
                    prompt_sha256=sha_bytes(identity['prompt'].encode()),
                    rendered_request_sha256=sha_bytes(json.dumps(p['request'],sort_keys=True,ensure_ascii=False).encode()),
                    source_plan_sha256=sha_bytes(path.read_bytes()),source_plan=str(path.resolve()),
                    experiment_contract=manifest['contract'],dataset=manifest['dataset'],stage=stage,
                    temperature=0,max_output_tokens=1024,thinking=False,
                    calls=p.get('calls',1),usage=p['usage'],finish_reason=p['finish_reason'],
                    raw_response=p['raw'],attempts=p.get('attempts',[]),
                    runtime_input_sha256=identity['runtime_hash'],
                    input_scope='question_only; no answers, gold evidence or retrieval context',
                    gold_exposed_to_models=False))
            previous=row.get(FIELD)
            if previous and previous!=cache:
                # Stage/path may change from copied prefix; content must not silently differ.
                assert previous['decomposed_questions']==cache['decomposed_questions']
                if previous['decomposition_metadata']['experiment_contract']!=cache['decomposition_metadata']['experiment_contract']:
                    migration=p.get('migrated_from',{})
                    assert 'qwen-decomposer-control-20261023-v2' in migration.get('path','')
                    old_path=Path(previous['decomposition_metadata']['source_plan'])
                    assert sha_bytes(old_path.read_bytes())==previous['decomposition_metadata']['source_plan_sha256']
                    old_plan=read(old_path)
                    for key in ['id','question','decomposed_questions','raw','usage']:
                        assert old_plan[key]==p[key], ('incompatible migrated plan',key)
                else:
                    assert previous['decomposition_metadata']['source_plan_sha256']==cache['decomposition_metadata']['source_plan_sha256']
            new[FIELD]=cache
        assert {k:v for k,v in new.items() if k!=FIELD}=={k:v for k,v in row.items() if k!=FIELD}
        result.append(new)
    assert set(by_id)<=set(r['id'] for r in rows)
    return result


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dataset',required=True,choices=['hotpotqa','two_wiki','musique']);ap.add_argument('--stage',required=True,choices=['smoke-100','full']);a=ap.parse_args()
    stage=OWNER/a.dataset/a.stage
    manifest=read(stage/'manifest.json')
    assert manifest['status']=='complete'
    expected=100 if a.stage=='smoke-100' else 1000
    assert manifest['completed']==expected
    plans=[(p,read(p)) for p in sorted((stage/'plans').glob('*.json'))]
    assert len(plans)==expected
    path=ROOT/'experiment/shared/00_1000_query'/(a.dataset+'.jsonl')
    before=path.read_bytes();rows=[json.loads(l) for l in before.splitlines() if l.strip()]
    assert len(rows)==len({r['id'] for r in rows})==1000
    after_rows=enrich(rows,plans,manifest,a.stage)
    after=('\n'.join(json.dumps(r,ensure_ascii=False) for r in after_rows)+'\n').encode()
    backup=OWNER/'dataset-cache-backups'/a.dataset/(sha_bytes(before)+'.jsonl')
    backup.parent.mkdir(parents=True,exist_ok=True)
    if not backup.exists():
        shutil.copy2(path,backup);backup.chmod(0o444)
    assert sha_bytes(backup.read_bytes())==sha_bytes(before)
    # Detect concurrent mutation rather than replacing a changed source.
    assert path.read_bytes()==before
    tmp=path.with_name(path.name+'.qwen-cache-tmp')
    with tmp.open('wb') as f:
        f.write(after);f.flush();os.fsync(f.fileno())
    os.chmod(tmp,path.stat().st_mode & 0o777)
    os.replace(tmp,path)
    check=[json.loads(l) for l in path.read_bytes().splitlines()]
    assert check==after_rows
    for old,new in zip(rows,check):
        assert old['id']==new['id']
        assert {k:v for k,v in old.items() if k!=FIELD}=={k:v for k,v in new.items() if k!=FIELD}
    audit=dict(dataset=a.dataset,stage=a.stage,cache_field=FIELD,cached_this_stage=expected,
               total_cached=sum(FIELD in r for r in check),original_fields_unchanged=True,
               legacy_deepseek_plans_unchanged=True,backup=str(backup),dataset_path=str(path),
               before_sha256=sha_bytes(before),after_sha256=sha_bytes(after),
               at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    target=stage/'dataset-cache-writeback-audit.json'
    target.write_text(json.dumps(audit,ensure_ascii=False,indent=2))
    print(json.dumps(audit,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
