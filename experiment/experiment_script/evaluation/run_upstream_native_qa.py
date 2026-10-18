#!/usr/bin/env python3
"""Upstream HippoRAG.qa unchanged, frozen Native Top5 replay, isolated imports.
No project hipporag code or prompt is imported. No index initialization/writes.
"""
import argparse,sys,json,hashlib,subprocess,time,os
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
ROOT=Path('/home/kaibo/DCF-RAG/DCF-RAG');UP=Path('/home/kaibo/DCF-RAG/baseline/hipporag-upstream-d5c8329')
sys.path.insert(0,str(UP/'src'))
import hipporag
from hipporag import HippoRAG
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.prompts.prompt_template_manager import PromptTemplateManager
from hipporag.utils.config_utils import BaseConfig
from hipporag.utils.misc_utils import QuerySolution
import pyarrow.parquet as pq

def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--limit',type=int,choices=(1,100),required=True);ap.add_argument('--workers',type=int,default=10);a=ap.parse_args()
 out=ROOT/f'experiment/experiment_results/upstream-native5-d5c8329-v1/smoke-{a.limit}'
 assert Path(hipporag.__file__).resolve().is_relative_to(UP)
 inventory={str(p.relative_to(UP)):sha(p) for p in (UP/'src').rglob('*.py')}
 expected=subprocess.check_output(['git','archive','d5c8329422e0a0b834a15874545cb6a74b4f9b26','src'],cwd=ROOT)
 import io,tarfile
 with tarfile.open(fileobj=io.BytesIO(expected)) as tar:
  for member in tar.getmembers():
   if member.isfile() and member.name.endswith('.py'):assert hashlib.sha256(tar.extractfile(member).read()).hexdigest()==inventory[member.name]
 old=ROOT/'experiment/experiment_results/jcr-r8-native5-full-20261018-v1/full/DIRECT/items'
 qs=[json.loads(l) for l in (ROOT/'experiment/shared/01_corpora/hotpotqa/runtime.jsonl').read_text().splitlines()][:a.limit]
 selected={r['id']:json.loads((old/f'{r["id"]}.json').read_text())['initial_context_ids'] for r in qs}
 table=pq.read_table(ROOT/'experiment/shared/02_indexs/hotpotqa/gemma-4-E4B-it-AWQ-INT4_bge-m3/chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
 texts=dict(zip(table['hash_id'].to_pylist(),table['content'].to_pylist()));del table
 config=BaseConfig(save_dir=str(out),llm_name='Qwen3.5-9B-AWQ-4bit',llm_base_url='http://127.0.0.1:9999/v1',temperature=0,max_new_tokens=2000,max_retry_attempts=0,dataset='hotpotqa',qa_top_k=5)
 os.environ.setdefault('OPENAI_API_KEY','EMPTY')
 manifest={'upstream_commit':'d5c8329422e0a0b834a15874545cb6a74b4f9b26','import_path':str(hipporag.__file__),'python_inventory':inventory,'mode':'unmodified upstream qa method and prompts; frozen Native5 same as JCR','ids':[r['id'] for r in qs],'workers':a.workers,'model':config.llm_name,'endpoint':config.llm_base_url,'max_tokens':2000,'runtime_gold_use':False}
 atomic(out/'run-manifest.json',manifest)
 def one(row):
  id=row['id'];p=out/'DIRECT/items'/f'{id}.json'
  if p.exists():
   d=json.loads(p.read_text())
   if d['status']=='success' and d['initial_context_ids']==selected[id]:return
   raise ValueError('incompatible item')
  # Minimal instance for unchanged qa(): no constructor/index/build or monkeypatch.
  rag=object.__new__(HippoRAG);rag.global_config=config;rag.prompt_template_manager=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'})
  rag.qa_llm=CacheOpenAI.from_experiment_config(config)
  try:
   keys=selected[id];solution=QuerySolution(question=row['question'],docs=[texts[k] for k in keys]);start=time.monotonic()
   answered,raw,meta=rag.qa([solution]);usage=meta[0]
   atomic(p,{'status':'success','query_id':id,'question':row['question'],'answer':answered[0].answer,'raw_response':raw[0],'initial_context_ids':keys,'context_ids':keys,'usage':usage,'latency_seconds':time.monotonic()-start,'upstream_commit':manifest['upstream_commit']})
  finally:
   if hasattr(rag.qa_llm,'close'):rag.qa_llm.close()
 with ThreadPoolExecutor(max_workers=a.workers) as pool:list(pool.map(one,qs))
 for path,digest in inventory.items():assert sha(UP/path)==digest
 atomic(out/'closed.json',{'completed':a.limit,'requested':a.limit,'source_unchanged':True,'runtime_gold_use':False})
 print('COMPLETE',out,flush=True)
if __name__=='__main__':main()
