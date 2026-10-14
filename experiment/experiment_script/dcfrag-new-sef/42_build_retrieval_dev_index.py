#!/usr/bin/env python3
"""Plan/build independent Native HippoRAG dev indexes; not a DCD experiment.
Uses full-source distractor corpora, never loads Gold sidecars. Plan by default.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import requests

ROOT = next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workspace', type=Path, default=ROOT/'experiment/experiment_results/sef-retrieval-development-v1')
    parser.add_argument('--dataset', choices=('hotpotqa','two_wiki','musique'), required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    owner=args.workspace.resolve()
    if not owner.is_relative_to((ROOT/'experiment/experiment_results').resolve()):
        raise ValueError('Index must be owned by the independent development experiment')
    corpus_path=owner/'inputs'/args.dataset/'corpus.jsonl'
    manifest=json.loads((owner/'inputs/manifest.json').read_text())
    if sha(corpus_path)!=manifest['datasets'][args.dataset]['files']['corpus.jsonl']:
        raise ValueError('Corpus changed')
    docs=[]
    for line in corpus_path.read_text().splitlines():
        row=json.loads(line)
        if set(row)!={'content'}:raise ValueError('Index input must contain only passage text')
        docs.append(row['content'])
    for endpoint,model in [('http://127.0.0.1:9999/v1','Qwen3.5-9B-AWQ-4bit'),('http://127.0.0.1:12001/v1','bge-m3')]:
        response=requests.get(endpoint+'/models',timeout=10,allow_redirects=False)
        response.raise_for_status()
        if model not in [r['id'] for r in response.json()['data']]:raise ValueError('Model identity mismatch')
    plan={'dataset':args.dataset,'passages':len(docs),'openie_requests_estimate_max':2*len(docs),
          'embedding_endpoint':'http://127.0.0.1:12001/v1','llm_endpoint':'http://127.0.0.1:9999/v1',
          'output':str(owner/'indexes'/args.dataset),'runtime_gold_access':'none','dcd_enabled':False,
          'scope':'independent controlled Native retrieval development corpus; not production/full-corpus optimum',
          'corpus_sha256':sha(corpus_path)}
    print(json.dumps(plan,ensure_ascii=False,indent=2))
    if not args.execute:return
    if Path(__file__).resolve().parent != owner/'scripts':raise ValueError('Execute only the experiment-owned script copy')
    from hipporag import HippoRAG
    from hipporag.utils.config_utils import BaseConfig
    output=owner/'indexes'/args.dataset
    if output.exists():raise FileExistsError('Do not rebuild an existing development index')
    cfg=BaseConfig(save_dir=str(output),dataset=args.dataset,llm_name='Qwen3.5-9B-AWQ-4bit',
        llm_base_url='http://127.0.0.1:9999/v1',embedding_model_name='bge-m3',
        embedding_base_url='http://127.0.0.1:12001/v1',embedding_provider='openai',
        embedding_return_as_normalized=True,vector_store_type='parquet',
        openie_mode='online',read_only_index=False,force_index_from_scratch=False,
        max_retry_attempts=0,temperature=0,max_new_tokens=2000,
        llm_extra_body={'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}})
    with HippoRAG(global_config=cfg) as rag:
        rag.index(docs)
    files={str(p.relative_to(output)):sha(p) for p in output.rglob('*') if p.is_file() and 'llm_cache' not in str(p)}
    plan.update(status='built_pending_retrieval_gate',files=files,finished_at=datetime.now(timezone.utc).isoformat())
    (owner/('index-build-'+args.dataset+'.json')).write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
