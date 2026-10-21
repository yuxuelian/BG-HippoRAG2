"""Freeze seed42 runtime projections/site configs without invoking any model."""
import hashlib,json,subprocess,sys
from pathlib import Path
import yaml
from common import ROOT,SHARED,OUTPUT,atomic

RUN='seed42-replication-v1'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
 common=SHARED/'common_config/common_config.yaml'
 models=yaml.safe_load(common.read_text())['model']
 for ds in ('hotpotqa','two_wiki','musique'):
  source=SHARED/'00_1000_query'/f'{ds}.jsonl'
  rows=[json.loads(l) for l in source.read_text().splitlines() if l.strip()]
  assert len(rows)==len({r['id'] for r in rows})==1000
  prepared=OUTPUT/RUN/'prepared'/ds;prepared.mkdir(parents=True,exist_ok=True)
  runtime=prepared/'runtime.jsonl'
  text=''.join(json.dumps({'id':r['id'],'question':r['question']},ensure_ascii=False)+'\n' for r in rows)
  if runtime.exists():assert runtime.read_text()==text
  else:runtime.write_text(text)
  site=OUTPUT/'site-manifests'/RUN/f'{ds}.json'
  if not site.exists():
   subprocess.run([sys.executable,str(Path(__file__).with_name('make_site_manifest.py')),'--dataset',ds,'--prepared',str(prepared),'--name',RUN],check=True)
  cfg=json.loads(site.read_text());cfg.update(common_config=str(common),native_cache_source=str(source),
    require_baseline_before_runtime=False,call_bound=40000,retrieval_call_bound=40000,
    dense_run_id=RUN,experiment='seed42-replication',model_identity=models['generate_llm']['chat_model'],endpoint=models['generate_llm']['api_base'])
  cfg['base_config'].update(embedding_base_url=models['embedding']['api_base'],
    reranker_base_url=models['reranker']['api_base'],reranker_model_name=models['reranker']['reranker_model'],
    llm_base_url=cfg['endpoint'],max_new_tokens=2000)
  cfg['config_hash']=hashlib.sha256(json.dumps(cfg['base_config'],sort_keys=True).encode()).hexdigest()
  cfg['comparability_key']=hashlib.sha256((sha(cfg['index_manifest'])+sha(runtime)+cfg['config_hash']).encode()).hexdigest()
  atomic(site,cfg)
  atomic(prepared/'approval.json',{'approved':True,'protocol':'fresh-direct-full-v1','dataset':ds,'count':1000,
   'arms':['dense-egr','native5','dense','egr','full-chain','egr-no-retrieval','native10','native-matched'],
   'runtime_sha256':sha(runtime),'index_manifest_sha256':cfg['index_manifest_sha256'],
   'human_authorized_gate_skip':True,'instruction':'所有 arm 通过 smoke-1 后，跳过 smoke-100，直接执行 full',
   'decomposition':'EGR activated only; max1 retry per ID; exact provided prompt; configured ds_llm'})
  print(site)

if __name__=='__main__':main()
