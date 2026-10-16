#!/usr/bin/env python3
"""At most five external decomposition calls. No key persistence or QA inference."""
import hashlib,json,os,re
from pathlib import Path
import yaml
from hipporag.question_planner import QuestionPlanner
from hipporag.qa_rescue import SequentialRescue,Passage
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 if OWNER!=ROOT/'experiment/experiment_results/diagnosis/DP01':raise ValueError('Owned script only')
 cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['siliconflow_llm']
 # Parse env as data, never execute/source shell instructions.
 for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
  line=line.strip()
  if not line or line.startswith('#') or '=' not in line:continue
  key,value=line.removeprefix('export ').split('=',1)
  if key.strip()=='SILICONFLOW_API_KEY':os.environ[key.strip()]=value.strip().strip('\"\'')
 model=cfg['chat_model'];endpoint=cfg['api_base']
 if model!='deepseek-ai/DeepSeek-V4.1-Flash':raise ValueError('Unexpected planner model')
 cases=[('synthetic-dependency','Where was the mentor of fictional athlete Luma born?'),('synthetic-comparison','Which fictional film has the older director, Amber or Birch?')]
 for ds in ('hotpotqa','two_wiki','musique'):
  row=json.loads(next(l for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines() if l.strip()))
  cases.append((ds+'-'+row['id'],row['question']))
 planner=QuestionPlanner(model,endpoint,'SILICONFLOW_API_KEY',json_mode='json_object')
 manifest={'scope':'five-call decomposition preflight, NOT QA/RAG gate','model':model,'endpoint':endpoint,'max_new_external_calls':5,'retry_policy':'none','qa_model':'Qwen3.5-9B-AWQ-4bit unchanged','runtime_gold_access':'none'}
 atomic(OWNER/'manifest.json',manifest)
 try:
  for name,q in cases:
   path=OWNER/'items'/f'{name}.json';identity=hashlib.sha256(json.dumps({'q':q,**manifest},sort_keys=True).encode()).hexdigest()
   if path.exists():
    old=json.loads(path.read_text())
    if old.get('status')=='success' and old.get('identity')==identity:print('reuse',name,flush=True);continue
    raise ValueError('Uncertain/incompatible previous call; inspect before retry')
   atomic(path,{'status':'started','identity':identity,'question':q})
   captured={}
   def plan_call(messages,schema,budget):
    raw,meta=planner(messages,schema,budget);captured.update({'raw':raw,'metadata':meta});return raw,meta
   # Stop immediately after the real plan is validated and reaches QA. Never call QA.
   class PlanReady(Exception):pass
   def no_qa(*args):raise PlanReady()
   engine=SequentialRescue(no_qa,lambda *a:[],lambda m:10,planner=plan_call)
   try:engine.run(q,[Passage('dummy','Not transmitted to planner')])
   except PlanReady:pass
   except Exception:
    atomic(path,{'status':'failed','identity':identity,'question':q,**captured});raise
   if not captured:raise ValueError('Planner not called')
   obj=json.loads(captured['raw'])
   atomic(path,{'status':'success','identity':identity,'question':q,'plan':obj,**captured})
   print(name,json.dumps(obj,ensure_ascii=False),flush=True)
 finally:planner.close()
 rows=[json.loads((OWNER/'items'/f'{name}.json').read_text()) for name,q in cases]
 usage={k:sum(r['metadata'][k] for r in rows) for k in ('prompt_tokens','completion_tokens','total_tokens')}
 atomic(OWNER/'summary.json',{'status':'completed','n':5,'usage':usage,'scope':manifest['scope'],'requires_semantic_review':True})
 print('usage',usage,flush=True)
if __name__=='__main__':main()
