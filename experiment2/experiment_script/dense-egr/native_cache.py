"""ID-bound Native Top-20 cache; consumers select ordered prefixes, never Gold."""
import hashlib,json
from pathlib import Path

def identity(cfg):
 fields={k:cfg[k] for k in ('dataset','index_manifest_sha256','src_tree','model_identity','endpoint')}
 fields['retrieval_config']={k:v for k,v in cfg['base_config'].items() if k in ('embedding_model_name','embedding_base_url','embedding_provider','linking_top_k','synonymy_edge_topk','synonymy_edge_sim_threshold','is_directed_graph','openie_mode')}
 fields['cache_producer']='native-ppr-top20-v2'
 return hashlib.sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()

def encode(sol,cfg,qid):
 import numpy as np
 result={'question':sol.question,'docs':list(sol.docs[:20]),'doc_scores':np.asarray(sol.doc_scores[:20]).tolist() if sol.doc_scores is not None else None,'doc_metadata':sol.doc_metadata[:20] if sol.doc_metadata is not None else None,'graph_seeds':sol.graph_seeds}
 if len(result['docs'])!=20:raise ValueError('Native Top-20 requires twenty passages')
 raw=json.dumps(result,sort_keys=True,ensure_ascii=False)
 return {'schema':'native-top20-v1','id':qid,'identity':identity(cfg),'result':result,'sha256':hashlib.sha256(raw.encode()).hexdigest()}

def decode(cache,cfg,row,top_k=5):
 if not isinstance(top_k,int) or top_k<1:raise ValueError('top_k must be positive')
 if not cache or top_k>20:return None
 if cache.get('schema')!='native-top20-v1' or cache.get('identity')!=identity(cfg) or cache.get('id')!=row['id']:return None
 r=cache['result']
 if r['question']!=row['question'] or len(r['docs'])!=20:return None
 if hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False).encode()).hexdigest()!=cache['sha256']:raise ValueError('native cache corrupt')
 for key in ('doc_scores','doc_metadata'):
  if r[key] is not None and len(r[key])!=20:raise ValueError('cache arrays misaligned')
 from hipporag.utils.misc_utils import QuerySolution
 import numpy as np
 return QuerySolution(**{**r,'docs':r['docs'][:top_k],'doc_metadata':r['doc_metadata'][:top_k] if r['doc_metadata'] is not None else None,'doc_scores':np.array(r['doc_scores'][:top_k]) if r['doc_scores'] is not None else None})

def load(cfg):
 path=cfg.get('native_cache_source')
 if not path:return {}
 return {r['id']:r['native_top20_cache'] for r in map(json.loads,Path(path).read_text().splitlines()) if r.get('native_top20_cache')}
