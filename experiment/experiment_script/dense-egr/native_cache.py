"""Experiment-only initial Native retrieval cache. No Gold fields enter keys or models."""
import hashlib,json
from pathlib import Path

def identity(cfg):
 fields={k:cfg[k] for k in ('dataset','index_manifest_sha256','src_tree','model_identity','endpoint')}
 fields['retrieval_config']={k:v for k,v in cfg['base_config'].items() if k not in ('llm_cache_dir','egr_subqueries','dense_enabled','egr_enabled')}
 return hashlib.sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()

def encode(sol,cfg,qid):
 import numpy as np
 result={'question':sol.question,'docs':list(sol.docs),'doc_scores':np.asarray(sol.doc_scores).tolist() if sol.doc_scores is not None else None,'doc_metadata':sol.doc_metadata,'graph_seeds':sol.graph_seeds}
 # Persist the complete original retrieval result (normally Top-30); consumers
 # still take exactly the same Top-5. This preserves downstream QA semantics.
 raw=json.dumps(result,sort_keys=True,ensure_ascii=False)
 return {'schema':'native-initial-v1','id':qid,'identity':identity(cfg),'result':result,'sha256':hashlib.sha256(raw.encode()).hexdigest()}

def decode(cache,cfg,row):
 if not cache:return None
 if cache.get('schema')!='native-initial-v1' or cache.get('identity')!=identity(cfg) or cache.get('id')!=row['id']:return None
 r=cache['result']
 if r['question']!=row['question'] or len(r['docs'])<5:return None
 if hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False).encode()).hexdigest()!=cache['sha256']:raise ValueError('native cache corrupt')
 from hipporag.utils.misc_utils import QuerySolution
 import numpy as np
 return QuerySolution(**{**r,'doc_scores':np.array(r['doc_scores']) if r['doc_scores'] is not None else None})

def load(cfg):
 path=cfg.get('native_cache_source')
 if not path:return {}
 return {r['id']:r.get('native_top5_cache') for r in map(json.loads,Path(path).read_text().splitlines()) if r.get('native_top5_cache')}
