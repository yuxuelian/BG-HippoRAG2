"""Targeted exact-tokenizer pressure test, local Qwen; not a quality gate."""
import json,hashlib
from pathlib import Path
import httpx,yaml
from hipporag.qa_rescue import SequentialRescue,Passage,RescueSettings
from hipporag.thinking_config import component_generation_body
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
def main():
 cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['generate_llm'];body=component_generation_body(cfg['extra_body'],'QA')
 assert cfg['api_base'].startswith('http://127.0.0.1:') and cfg['chat_model']=='Qwen3.5-9B-AWQ-4bit'
 qid='5a7ef18c55429934daa2fc84';old=json.loads((OWNER/'old-dsrr-full/hotpotqa/C001/items'/f'{qid}.json').read_text())
 plan=json.loads((OWNER/'decomposed-questions/items/hotpotqa'/f'{qid}.json').read_text());events=[]
 passages=[Passage(**p) for p in old['result']['context']]
 out=OWNER/'repair-budget-pressure';out.mkdir(exist_ok=True)
 with httpx.Client(timeout=180) as client:
  def count(messages):
   r=client.post('http://127.0.0.1:12030/tokenize',json={'model':cfg['chat_model'],'messages':messages,'add_generation_prompt':True,'chat_template_kwargs':body['chat_template_kwargs']});r.raise_for_status();return r.json()['count']
  def llm(messages,schema,budget):
   assert schema is None
   payload={**body,'model':cfg['chat_model'],'messages':messages,'max_tokens':budget,'temperature':0}
   path=out/(hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()+'.json')
   if path.exists():response=json.loads(path.read_text())
   else:
    r=client.post(cfg['api_base']+'/chat/completions',json=payload);r.raise_for_status();response=r.json();path.write_text(json.dumps(response,ensure_ascii=False,indent=2)+'\n')
   ch=response['choices'][0];return ch['message']['content'],{**response['usage'],'finish_reason':ch['finish_reason']}
  result=SequentialRescue(llm,lambda *a:[],count,RescueSettings(rounds_per_step=0,input_tokens=4000,answer_tokens=cfg['max_tokens']),events.append,output_protocol='lines_v1',repair_mode=True).run(old['question'],passages,decomposed_questions=plan['decomposed_questions'])
  assert any(e['kind']=='context_fit' for e in events)
  assert all(e['input_tokens']<=4000 for e in events if e['kind']=='request')
  assert len(result['context'])==len(passages)
  result['context']=[vars(p) for p in result['context']]
  (out/'result.json').write_text(json.dumps({'status':'passed_budget_invariants','pressure_input_tokens':4000,'caveat':'deliberately tighter budget than standard8000; not a quality gate','result':result},ensure_ascii=False,indent=2)+'\n')
  print('PASSED',result['answer'],'fits',sum(e['kind']=='context_fit' for e in events),'store',len(passages))
if __name__=='__main__':main()
