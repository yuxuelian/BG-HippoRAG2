#!/usr/bin/env python3
"""Isolated v2 protocol validation on saved Gold-blind requests; never writes old runs."""
import argparse
import hashlib
import json
import time
from pathlib import Path
import requests
from answer_contract_v2 import SYSTEM, extract_answer
from run import atomic, owned_output


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--request-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--structured',action='store_true', help='Decoder-constrained JSON answer or explicit abstention')
    p.add_argument('--execute',action='store_true')
    a=p.parse_args();output=owned_output(a.output,[a.request_dir])
    sources=sorted(a.request_dir.glob('*-request.json'))
    if not sources:raise ValueError('No original request snapshots')
    print(f'{len(sources)*2} local QA calls, two backends, unchanged temperature and max_tokens; v2 prompt only')
    if not a.execute:return
    if output.exists():raise FileExistsError('Use fresh isolated diagnostic output')
    output.mkdir(parents=True);report=[]
    for source in sources:
        original=json.loads(source.read_text());payload=json.loads(json.dumps(original))
        payload['messages'][0]['content']=SYSTEM
        if a.structured:
            payload['messages'][0]['content'] = ('Use only the supplied context. Return a JSON object with answerable and answer. '
                'If the context establishes the answer, set answerable=true and answer to a concise name, place, number or phrase of at most 12 words. '
                'Otherwise set answerable=false and answer=null. Do not explain or use external knowledge.')
            payload['response_format'] = {'type':'json_schema','json_schema':{'name':'concise_answer','strict':True,'schema':{
                'type':'object','properties':{'answerable':{'type':'boolean'},'answer':{'anyOf':[{'type':'string','maxLength':120},{'type':'null'}]}},
                'required':['answerable','answer'],'additionalProperties':False}}}
        for port in (12030,12031):
            key=f'{source.stem}-{port}';atomic(output/f'{key}-request.json',payload);tick=time.perf_counter()
            row={'case':source.stem,'port':port,'original_request_sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
            try:
                # Server's tokenizer endpoint includes chat template overhead.
                tok=requests.post(f'http://127.0.0.1:{port}/tokenize',json={'model':payload['model'],'messages':payload['messages'],'add_generation_prompt':True,'chat_template_kwargs':{'enable_thinking':False}},timeout=30,allow_redirects=False)
                tok.raise_for_status();count=tok.json()['count'];row['input_tokens']=count
                if count>10000 or count+payload['max_tokens']>12288:raise ValueError('Input/token window guard exceeded; do not silently drop evidence')
                resp=requests.post(f'http://127.0.0.1:{port}/v1/chat/completions',json=payload,timeout=600,allow_redirects=False);resp.raise_for_status();body=resp.json();atomic(output/f'{key}-response.json',body)
                ch=body['choices'][0];row.update(finish_reason=ch['finish_reason'],usage=body.get('usage'))
                if a.structured:
                    if ch['finish_reason'] != 'stop': raise ValueError('Structured output did not finish normally')
                    obj=json.loads(ch['message']['content'])
                    if obj['answerable'] is False and obj['answer'] is None: answer='Unknown'
                    elif obj['answerable'] is True and isinstance(obj['answer'],str):
                        answer=obj['answer'].strip()
                        if not answer or len(answer.split())>12:raise ValueError('Structured answer not concise')
                    else:raise ValueError('Inconsistent structured abstention')
                    protocol='structured_answer_or_abstention_v3'
                else:
                    answer,protocol=extract_answer(ch['message']['content'],{'finish_reason':ch['finish_reason']})
                row.update(status='protocol_pass',answer=answer,protocol=protocol)
            except Exception as e:row.update(status='failed',error=repr(e))
            row['seconds']=time.perf_counter()-tick;report.append(row);atomic(output/'summary.json',{'results':report,'quality':'not evaluated; failure cases diagnostic only, not canonical smoke gate or full promotion','scope':'v2 system prompt, no evidence change, no max_tokens change'})
            print(json.dumps(row,ensure_ascii=False),flush=True)
    if any(r['status']!='protocol_pass' for r in report):raise SystemExit('Protocol validation failed; no promotion')


if __name__=='__main__':main()
