from __future__ import annotations
import hashlib,json
from pathlib import Path
from hipporag.utils.config_utils import BaseConfig
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
DATASETS=('hotpotqa','musique','two_wiki')
def resolve_paths(dataset):
    corpus = ROOT / 'experiment/shared/01_corpora' / dataset
    index = ROOT / 'experiment/shared/02_indexs' / dataset
    seal_path = index / 'SEALED.json'
    if not seal_path.is_file():
        raise FileNotFoundError(f'missing sealed index manifest: {seal_path}')
    seal = json.loads(seal_path.read_text(encoding='utf8'))
    native = seal.get('native_index_manifest')
    if not native:
        raise ValueError(f'{seal_path} has no native_index_manifest')
    root = index / Path(native).parent
    return {
        'queries': corpus / 'runtime.jsonl',
        'corpus': corpus / 'corpus.jsonl',
        'index': root,
        'sealed': seal_path,
        'manifest': root / Path(native).name,
        'build_manifest': index / 'index_build_report.json',
        'chunk_metadata': root / 'chunk_metadata.json',
        'graph': root / 'graph.pickle',
        'openie_state': root / 'openie_state.json',
    }
def load_runtime_items(path,limit):
    if limit not in (1, 10, 100, 1000): raise ValueError('limit must be 1, 10, 100, or 1000')
    out=[]
    for line in path.read_text(encoding='utf8').splitlines():
        if line.strip():
            x=json.loads(line); out.append({'id':x['id'],'question':x['question']})
            if len(out)==limit: break
    if len(out)!=limit: raise ValueError(f'only {len(out)} rows available')
    if len({x['id'] for x in out})!=len(out): raise ValueError('duplicate query IDs')
    return out
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
def index_fingerprint(paths):
    return {'build_manifest_sha256':sha(paths['build_manifest']),'chunk_metadata_sha256':sha(paths['chunk_metadata']),'graph_sha256':sha(paths['graph']),'index_manifest_sha256':sha(paths['manifest']),'openie_state_sha256':sha(paths['openie_state']),'sealed_index_sha256':sha(paths['sealed'])}
def parse_sealed_index_config(paths,dataset,cache_dir):
    m=json.loads(paths['manifest'].read_text(encoding='utf8')); emb=m['embedding']; op=m.get('openie',{}).get('identity',{}); producer=m.get('openie',{}).get('producer',{}); graph=m.get('graph_construction',{})
    return BaseConfig(save_dir=str(paths['index'].parent),llm_name=op.get('model_name','Qwen3.5-9B-AWQ-INT4'),llm_base_url='http://127.0.0.1:9999/v1',llm_api_key_env=None,embedding_model_name=emb.get('model_name','bge-m3'),embedding_base_url=emb.get('base_url'),embedding_provider=emb.get('provider','openai'),embedding_return_as_normalized=bool(emb.get('normalized',True)),embedding_max_seq_len=int(emb.get('max_sequence_length',2048)),openie_mode='online',openie_ner_max_tokens=int(op.get('ner_max_tokens',2048)),openie_triple_max_tokens=int(op.get('triple_max_tokens',4096)),synonymy_edge_topk=int(graph.get('synonymy_edge_topk',16)),synonymy_edge_sim_threshold=float(graph.get('synonymy_edge_sim_threshold',0.8)),is_directed_graph=bool(m.get('is_directed_graph',False)),read_only_index=True,llm_cache_dir=str(cache_dir),dataset=dataset,vector_store_type=emb.get('vector_store_type','parquet'),linking_top_k=5,retrieval_top_k=30)
def write_json(path,payload):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
