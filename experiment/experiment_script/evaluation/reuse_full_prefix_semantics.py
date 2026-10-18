"""Copy compatible prefix judge scores, recomputing source-bound cache contract.
No API calls. Never change score/reason or original files.
"""
import json,hashlib,shutil
from pathlib import Path
import yaml
from semantic_evaluate import ROOT,PROMPT,prompt_template,judge_messages,digest,atomic
B=ROOT/'experiment/experiment_results'
run=B/'jcr-r8-native5-full-20261018-v1/full'
out=B/'semantic-metrics-v2/jcr-r8-native5-full-20261018-v1-full'
cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['siliconflow_llm'];identity={k:cfg[k] for k in ('api_base','chat_model','extra_body','max_tokens')};identity['temperature']=0
gold={r['id']:r for r in map(json.loads,(ROOT/'experiment/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl').read_text().splitlines())}
sources={'DIRECT':('native5-forced-dsrr-20261018-v4-smoke-100','C000'),'JOINT':('jcr-r8-rules-20261018-v1-smoke-100','JOINT')};copied=[]
for c in json.loads((run/'prefix-copy-verification.json').read_text()):
 arm=c['arm'];id=c['id'];item=json.loads(Path(c['destination']).read_text());srcdir,oldarm=sources[arm];old=B/'semantic-metrics-v2'/srcdir/oldarm/'items'/f'{id}.json'
 # EM1 never used judge; older scorer did not persist its item, no paid call needed.
 if not old.exists():continue
 score=json.loads(old.read_text());g=gold[id];data={'question':item['question'],'gold_answers':g['answers'],'prediction':item['answer'],'official_evidence':g['gold_evidence']['evidence']}
 fp=digest({'data':data,'judge':identity,'prompt_template':prompt_template.template,'messages':judge_messages(data),'source_sha256':hashlib.sha256(Path(c['destination']).read_bytes()).hexdigest()})
 if score['contract']!=fp:raise ValueError('prefix judge contract not exact, do not reuse')
 target=out/arm/'items'/f'{id}.json'
 if not target.exists():atomic(target,{**score,'arm':arm})
 copied.append({'arm':arm,'id':id,'source':str(old),'destination':str(target)})
atomic(out/'prefix-score-reuse.json',copied);print('compatible paid judge scores reused',len(copied))
