#!/usr/bin/env python3
"""Frozen-context local-only comparison. Gold used only after all generation."""
import argparse,hashlib,json,time
from collections import Counter
from pathlib import Path
import httpx,yaml
from hipporag.qa_rescue import SequentialRescue,Passage,RescueSettings
from hipporag.line_qa_protocol import ANSWER_INSTRUCTION,parse_answer
from hipporag.thinking_config import component_generation_body
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
OUT=OWNER/'line-protocol-repair-v7'
ARMS=('lines_direct','lines_chain_repaired')
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--limit',type=int,choices=(1,10,100),required=True);a=ap.parse_args()
 cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['generate_llm']
 assert cfg['chat_model']=='Qwen3.5-9B-AWQ-4bit' and cfg['api_base'].startswith('http://127.0.0.1:')
 body=component_generation_body(cfg['extra_body'],'QA');assert not body['enable_thinking']
 rows=[json.loads(l) for l in (ROOT/'experiment/shared/01_corpora/hotpotqa/runtime.jsonl').read_text().splitlines()][:a.limit]
 # Same registered original Native20 context, no live retrieval/index or Gold.
 prepared=[]
 for row in rows:
  source=load(OWNER/'old-dsrr-full/hotpotqa/C001/items'/f'{row["id"]}.json')
  base=load(ROOT/'experiment/experiment_results/unified-qa-full-01/hotpotqa/native-top20/items'/f'{row["id"]}.json')
  plan=load(OWNER/'decomposed-questions/items/hotpotqa'/f'{row["id"]}.json')
  assert source['question']==row['question']==plan['question'] and [p['id'] for p in source['initial_context']]==base['keys']
  prepared.append({'id':row['id'],'question':row['question'],'passages':source['initial_context'],'subquestions':plan['decomposed_questions']})
 contract={'model':cfg['chat_model'],'endpoint':cfg['api_base'],'body':body,'output_tokens':int(cfg['max_tokens']),
           'input_tokens':8000,'context_window':int(cfg['context_window']),'arms':ARMS,'retrieval':'disabled',
           'source_hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ('src/hipporag/qa_rescue.py','src/hipporag/line_qa_protocol.py')},
           'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'runtime_gold':'none'}
 fp=digest(contract)
 if (OUT/'contract.json').exists():assert load(OUT/'contract.json')==json.loads(json.dumps(contract))
 else:atomic(OUT/'contract.json',contract)
 with httpx.Client(timeout=180,follow_redirects=False) as client:
  models=client.get(cfg['api_base']+'/models');models.raise_for_status();assert cfg['chat_model'] in [m['id'] for m in models.json()['data']]
  for row in prepared:
   for arm in ARMS:
    target=OUT/arm/'items'/f'{row["id"]}.json'
    if target.exists():
     old=load(target)
     if old['status']=='success' and old['fingerprint']==fp:continue
     raise RuntimeError('Previous failed item requires diagnosis before resend')
    calls=[];events=[]
    def token_count(messages):
     r=client.post('http://127.0.0.1:12030/tokenize',json={'model':cfg['chat_model'],'messages':messages,'add_generation_prompt':True,'chat_template_kwargs':body['chat_template_kwargs']});r.raise_for_status();return r.json()['count']
    def llm(messages,schema,budget):
     assert schema is None,'Line output must not send JSON schema'
     n=token_count(messages)
     if n>8000 or n+budget>cfg['context_window']:raise ValueError('Context budget exceeded')
     payload={**body,'model':cfg['chat_model'],'messages':messages,'temperature':0,'max_tokens':budget}
     path=OUT/'requests'/f'{digest(payload)}.json'
     if path.exists():
      stored=load(path);assert stored['status']=='responded' and stored['payload']==payload
     else:
      prior=OWNER/'line-protocol-repair-v6/requests'/path.name
      if prior.exists():
       stored=load(prior);assert stored['status']=='responded' and stored['payload']==payload
       atomic(path,{**stored,'reused_from':str(prior)})
      else:
       atomic(path,{'status':'started','payload':payload});start=time.monotonic()
       r=client.post(cfg['api_base']+'/chat/completions',json=payload)
       stored={'status':'responded','payload':payload,'http_status':r.status_code,'response':r.json(),'seconds':time.monotonic()-start};atomic(path,stored)
     assert stored['http_status']==200
     response=stored['response'];choice=response['choices'][0]
     meta={**response['usage'],'finish_reason':choice['finish_reason'],'effective_thinking':False}
     calls.append({'metadata':meta,'request':str(path)})
     if choice['finish_reason']!='stop':raise ValueError('Incomplete output')
     return choice['message']['content'],meta
    try:
     passages=[Passage(**p) for p in row['passages']]
     if arm=='lines_chain_repaired':
      settings=RescueSettings(rounds_per_step=0,answer_tokens=cfg['max_tokens'],seed_tokens=cfg['max_tokens'])
      result=SequentialRescue(llm,lambda *args:(_ for _ in ()).throw(AssertionError('No retrieval')),token_count,settings,events.append,output_protocol='lines_v1',repair_mode=True).run(row['question'],passages,decomposed_questions=row['subquestions'])
      answer=result['answer']
     else:
      data={'original_question':row['question'],'current_question':row['question'],'completed_qa':[],
            'context_all':[{'passage_id':f'p{j+1}' if arm=='lines_direct' else p.id,'text':p.text} for j,p in enumerate(passages)]}
      instruction='Answer the question using supplied context. No reasoning or explanations. '
      instruction+=('Return only Answer: followed by a concise answer, at most 40 words. Use Unknown if evidence is insufficient.' if arm=='short_direct' else ANSWER_INSTRUCTION)
      raw,meta=llm([{'role':'system','content':instruction},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],None,cfg['max_tokens'])
      if arm=='lines_direct':
       obj=parse_answer(raw)
       if not set(obj['evidence_ids'])<={f'p{j+1}' for j in range(len(passages))}:raise ValueError('Unknown citation')
       answer=obj['answer'] if obj['answerable'] else 'Unknown'
      else:
       if not raw.startswith('Answer:') or len(raw.strip().splitlines())!=1:raise ValueError('Malformed short answer')
       answer=raw[len('Answer:'):].strip()
       if not answer or len(answer.split())>40:raise ValueError('Nonconcise answer')
      result={'answer':answer,'context':[vars(p) for p in passages]}
     atomic(target,{'status':'success','fingerprint':fp,'query_id':row['id'],'question':row['question'],'answer':answer,'calls':calls,'events':events,'fallback':result.get('fallback',False),'context_ids':[p.id for p in passages]})
     print('SUCCESS',arm,row['id'],answer,flush=True)
    except Exception as error:
     atomic(OUT/arm/'failures'/f'{row["id"]}.json',{'status':'failed','error':repr(error),'calls':calls,'events':events})
     raise
 # Offline-only evaluation begins here.
 from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
 goldrows={x['id']:x for x in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.jsonl').read_text().splitlines())}
 evidence={}
 for x in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl').read_text().splitlines()):
  g=x.get('gold_evidence') or x['official_evidence'];evidence[x['id']]={'chunk-'+hashlib.md5((e['title']+'\n'+e['text']).encode()).hexdigest() for e in g['evidence']}
 summary={'requested':a.limit,'stage':f'smoke-{a.limit}','contract':fp,'selection':'hold','arms':{}}
 for arm in ARMS:
  items=[load(OUT/arm/'items'/f'{x["id"]}.json') for x in prepared];pred=[x['answer'] for x in items];gold=[goldrows[x['id']]['answers'] for x in prepared]
  em=QAExactMatch().calculate_metric_scores(gold,pred)[0];f1=QAF1Score().calculate_metric_scores(gold,pred)[0]
  s={'completed':len(items),'failed':0,**em,**f1,'calls':sum(len(x['calls']) for x in items),'fallback':sum(x['fallback'] for x in items),'runtime_gold':'none'}
  for k in ('prompt_tokens','completion_tokens','total_tokens'):s[k]=sum(c['metadata'][k] for x in items for c in x['calls'])
  for k in (1,2,5):s[f'recall_at_{k}']=sum(len(set(x['context_ids'][:k])&evidence[x['query_id']])/len(evidence[x['query_id']]) for x in items)/len(items)
  s['coverage_at_5']=s['recall_at_5'];s['full_support_at_5']=sum(evidence[x['query_id']]<=set(x['context_ids'][:5]) for x in items)/len(items)
  s['fcr']=sum(evidence[x['query_id']]<=set(x['context_ids']) for x in items)/len(items)
  s['avg_context_characters']=sum(sum(len(p['text']) for p in x['passages']) for x in prepared)/len(prepared)
  summary['arms'][arm]=s
 atomic(OUT/f'summary-{a.limit}.json',summary)
 with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as stream:stream.write(f'\n- line-protocol-repair-v7 smoke-{a.limit} {a.limit}/{a.limit} all3; `{OUT/f"summary-{a.limit}.json"}`; contract {fp}; hold; local-only; Gold offline; fixed-context; no retrieval.\n')
 print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
