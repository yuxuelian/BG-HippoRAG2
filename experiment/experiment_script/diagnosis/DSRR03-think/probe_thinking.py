#!/usr/bin/env python3
"""One probe call to inspect ds_llm thinking response shape. No QA, no retry."""
import json,os
from pathlib import Path
import httpx,yaml
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=ROOT/'experiment/experiment_results/diagnosis/DSRR03-think'
def main():
    cfg=yaml.safe_load((ROOT/'experiment/shared/common_config/common_config.yaml').read_text())['model']['ds_llm']
    for line in (ROOT/'experiment/shared/common_config/.env').read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            k,v=line.removeprefix('export ').split('=',1)
            if k.strip()=='DS_API_KEY':os.environ[k.strip()]=v.strip().strip('"\'')
    out=OWNER/'probe'
    if (out/'response.json').exists():raise FileExistsError('Preserve probe; new dir needed')
    payload={'model':cfg['chat_model'],'messages':[
        {'role':'system','content':'Decompose the question into 1-4 short subquestions. Return JSON {"subquestions":[...]} only.'},
        {'role':'user','content':json.dumps({'question':'Where was the director of film The Phantom Carriage (1958 Film) born?'})}],
        'temperature':0,'max_tokens':4000,'enable_thinking':True,'chat_template_kwargs':{'enable_thinking':True},
        'response_format':{'type':'json_object'}}
    with httpx.Client(timeout=300,follow_redirects=False,headers={'Authorization':'Bearer '+os.environ['DS_API_KEY']}) as c:
        r=c.post(cfg['api_base'].rstrip('/')+'/chat/completions',json=payload)
    out.mkdir(parents=True);(out/'request.json').write_text(json.dumps({**payload,'messages':payload['messages']},ensure_ascii=False,indent=2))
    (out/'response.json').write_text(json.dumps({'status_code':r.status_code,'body':r.json() if r.status_code==200 else r.text},ensure_ascii=False,indent=2))
    body=r.json();choice=body['choices'][0];msg=choice['message']
    print('status',r.status_code,'finish',choice['finish_reason'])
    print('content_keys',list(msg.keys()))
    print('content_is_json',bool(msg.get('content')) , 'reasoning_len',len(msg.get('reasoning_content') or ''))
    print('usage',body.get('usage'))
if __name__=='__main__':main()
