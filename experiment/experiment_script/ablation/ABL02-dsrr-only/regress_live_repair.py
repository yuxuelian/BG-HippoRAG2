#!/usr/bin/env python3
"""Fixed-prefix repaired DSRR with real local retrieval; never external decomposition."""
import argparse,json,hashlib,time
from pathlib import Path
import httpx,yaml
from hipporag import HippoRAG
from hipporag.utils.config_utils import BaseConfig
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.qa_rescue import SequentialRescue,Passage,RescueSettings,merge_passages
from hipporag.qa_rescue_adapter import HippoRescueAdapter
from hipporag.thinking_config import component_generation_body
from runner_support import resolve_paths,parse_sealed_index_config,load_runtime_items
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
OUT=OWNER/'repair-live-v1'
def load(p):return json.loads(p.read_text())
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--limit',type=int,choices=(1,10),required=True);ap.add_argument('--targeted',action='store_true');a=ap.parse_args()
 shared=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['generate_llm'];body=component_generation_body(shared['extra_body'],'QA')
 assert shared['chat_model']=='Qwen3.5-9B-AWQ-4bit' and shared['api_base'].startswith('http://127.0.0.1:') and not body['enable_thinking']
 global OUT
 paths=resolve_paths('hotpotqa');rows=load_runtime_items(paths['queries'],a.limit)
 if a.targeted:
  OUT=OWNER/'repair-targeted-v1'
  chosen={'5ae446175542995ad6573d1f','5a7ef18c55429934daa2fc84','5a8790785542993e715abfac','5a75f0ea5542994ccc91866c','5a8393665542990548d0b1ea'}
  rows=[r for r in load_runtime_items(paths['queries'],1000) if r['id'] in chosen]
 cfg=parse_sealed_index_config(paths,'hotpotqa',OUT/'recognition-cache')
 cfg.qa_tokenizer_url='http://127.0.0.1:12030/tokenize';cfg.reranker_base_url='http://127.0.0.1:12002/v1';cfg.reranker_model_name='bge-reranker-v2-m3'
 cfg.qa_dense_candidate_top_k=30;cfg.llm_extra_body=body
 contract={'engine_sha':hashlib.sha256((ROOT/'src/hipporag/qa_rescue.py').read_bytes()).hexdigest(),'script_sha':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'qa':shared,'context':'frozenNative20; rescueNative10','output_protocol':'lines_v1','repair_mode':True,'gold_runtime':'none'}
 # shared YAML may contain credential references: retain only public request identity.
 contract['qa']={k:shared[k] for k in ('chat_model','api_base','max_tokens','context_window','extra_body')}
 if (OUT/'contract.json').exists():assert load(OUT/'contract.json')==contract
 else:atomic(OUT/'contract.json',contract)
 start=time.monotonic()
 with HippoRAG(global_config=cfg) as rag:
  if not rag.ready_to_retrieve:rag.prepare_retrieval_objects()
  runtime_cfg=BaseConfig(llm_name=shared['chat_model'],llm_base_url=shared['api_base'],temperature=0,max_new_tokens=shared['max_tokens'],max_retry_attempts=0,llm_extra_body=body,llm_cache_dir=str(OUT/'recognition-cache'))
  runtime=CacheOpenAI.from_experiment_config(runtime_cfg);rag.qa_llm=runtime;rag.extraction_llm=runtime
  if rag.rerank_filter is not None:rag.rerank_filter.llm_infer_fn=runtime.infer
  cfg.llm_name=shared['chat_model']
  try:
   for row in rows:
    qid=row['id'];target=OUT/'items'/f'{qid}.json'
    if target.exists():
     assert load(target)['status']=='success';continue
    original=load(OWNER/'old-dsrr-full/hotpotqa/C001/items'/f'{qid}.json');plan=load(OWNER/'decomposed-questions/items/hotpotqa'/f'{qid}.json');assert plan['question']==row['question']==original['question']
    adapter=HippoRescueAdapter(rag);events=[]
    try:
     def emit(event):events.append(event);atomic(OUT/'traces'/f'{qid}.json',{'events':events})
     def llm(messages,schema,budget):
      assert schema is None
      payload={**body,'model':shared['chat_model'],'messages':messages,'max_tokens':budget,'temperature':0};h=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest();p=OUT/'requests'/f'{h}.json'
      if p.exists():x=load(p);assert x['status']=='responded'
      else:
       atomic(p,{'status':'started','payload':payload})
       r=adapter.http.post(shared['api_base']+'/chat/completions',json=payload);r.raise_for_status();x={'status':'responded','payload':payload,'response':r.json()};atomic(p,x)
      z=x['response'];choice=z['choices'][0];return choice['message']['content'],{**z['usage'],'finish_reason':choice['finish_reason']}
     def retrieve(seed,round_number):
      h=hashlib.sha256(seed.encode()).hexdigest();p=OUT/'retrieval'/f'{h}.json'
      if p.exists():return [Passage(**x) for x in load(p)['passages']]
      n,d=adapter.branches(seed,10,0,round_number);result=merge_passages(n,d);atomic(p,{'query':seed,'passages':[vars(p) for p in result]});return result
     settings=RescueSettings(answer_tokens=shared['max_tokens'],seed_tokens=shared['max_tokens'])
     result=SequentialRescue(llm,retrieve,adapter.token_count,settings,emit,output_protocol='lines_v1',repair_mode=True).run(row['question'],[Passage(**p) for p in original['initial_context']],decomposed_questions=plan['decomposed_questions'])
     result['context']=[vars(p) for p in result['context']]
     atomic(target,{'status':'success','query_id':qid,'question':row['question'],'result':result})
     print('SUCCESS',qid,result['answer'],'rounds',result['rescue_rounds'],flush=True)
    except Exception as error:
     atomic(OUT/'failures'/f'{qid}.json',{'error':repr(error),'events':events});raise
    finally:adapter.close()
  finally:runtime.close()
 from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
 gold={r['id']:r for r in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.jsonl').read_text().splitlines())}
 items=[load(OUT/'items'/f'{r["id"]}.json') for r in rows];pred=[x['result']['answer'] for x in items];answers=[gold[x['query_id']]['answers'] for x in items]
 summary={'requested':len(rows),'completed':len(items),'failed':0,'wall_seconds_this_invocation':time.monotonic()-start,**QAExactMatch().calculate_metric_scores(answers,pred)[0],**QAF1Score().calculate_metric_scores(answers,pred)[0], 'rescue_rounds':sum(x['result']['rescue_rounds'] for x in items),'calls':sum(len(x['result']['calls']) for x in items),'selection':'hold','runtime_gold':'none'}
 atomic(OUT/f'summary-{a.limit}.json',summary)
 with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as f:f.write(f'\n- repair-live-v1 smoke-{a.limit} {len(items)}/{a.limit}; `{OUT/f"summary-{a.limit}.json"}`; local-only online retrieval; hold; evidence metrics pending offline audit.\n')
 print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
