#!/usr/bin/env python3
"""Conservative manifest comparison. Unknown fields are NOT assumed equivalent."""
import argparse,json,hashlib
from pathlib import Path
from offline_analysis_common import load_json,load_jsonl

FIELDS=('qa_model','qa_model_revision','qa_endpoint','embedding_model','embedding_revision','prompt_sha256','corpus_sha256','ordered_ids_sha256','context_top_k','max_input_tokens','max_output_tokens','temperature','evaluator_version')


def flatten(obj,prefix=''):
    out={}
    if isinstance(obj,dict):
        for k,v in obj.items():out.update(flatten(v,f'{prefix}.{k}' if prefix else str(k)))
    elif isinstance(obj,(str,int,float,bool)) or obj is None:out[prefix]=obj
    return out


def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline-dir',type=Path,required=True);p.add_argument('--candidate-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--field-map',type=Path,help='Explicit JSON {field: {baseline: dotted_path, candidate: dotted_path}}. No heuristic alias matching.')
    a=p.parse_args();sources={};manifests={}
    for name,path in [('baseline',a.baseline_dir),('candidate',a.candidate_dir)]:
        candidates=[path/'run-manifest.json',path/'run-contract.json'];found=next((p for p in candidates if p.exists()),None)
        if found is None:raise FileNotFoundError(f'No run manifest in {path}')
        manifests[name]=flatten(load_json(found));sources[name]={'manifest':str(found.resolve()),'sha256':hashlib.sha256(found.read_bytes()).hexdigest()}
    mapping=load_json(a.field_map) if a.field_map else {};checks={}
    for field in FIELDS:
        paths=mapping.get(field,{'baseline':field,'candidate':field});values={side:manifests[side].get(paths[side]) for side in ('baseline','candidate')}
        state='unknown' if any(v is None for v in values.values()) else 'match' if values['baseline']==values['candidate'] else 'mismatch'
        checks[field]={'paths':paths,'values':values,'state':state}
    result={'sources':sources,'fields':checks,'comparability':'verified_match' if all(v['state']=='match' for v in checks.values()) else 'not_established','flat_manifests':manifests,
            'note':'Different Top5/Top20 can be a declared method budget difference but not identical-budget control. Missing model revision or prompt identity cannot prove equivalent deployment. Supply an evidence-backed field map, not guessed aliases.'}
    if a.output.exists():raise FileExistsError('Refusing to overwrite audit')
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2));print(result['comparability'])
if __name__=='__main__':main()
