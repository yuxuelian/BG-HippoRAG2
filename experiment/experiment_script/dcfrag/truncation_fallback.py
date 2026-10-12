#!/usr/bin/env python3
"""One opt-in structured retry ONLY for Answer:-prefixed output-budget exhaustion.

Ordinary text requests remain unchanged. Offline recovery uses original saved
request/response, never writes upstream successes or changes running queues.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse
import requests
from budget_control_runtime import atomic, owned_output

SCHEMA = {'type': 'object', 'properties': {
    'answerable': {'type': 'boolean'},
    'answer': {'anyOf': [{'type': 'string', 'maxLength': 160}, {'type': 'null'}]}},
    'required': ['answerable', 'answer'], 'additionalProperties': False}


def eligible(request, response):
    choices = response.get('choices') or []
    if len(choices) != 1: return False
    choice = choices[0]; text = choice.get('message', {}).get('content')
    used = response.get('usage', {}).get('completion_tokens')
    cap = request.get('max_tokens')
    return (choice.get('finish_reason') == 'length' and isinstance(text, str)
            and re.match(r'^\s*Answer\s*:', text, re.IGNORECASE) is not None
            and isinstance(cap, int) and cap > 0 and isinstance(used, int) and used >= cap)


def retry_payload(original):
    if 'response_format' in original: raise ValueError('Already structured; no recursive fallback')
    payload = json.loads(json.dumps(original))
    instruction = ('This is a formatting recovery request. Return only JSON with answerable and answer. '
                   'Use exactly the supplied context, not external knowledge. '
                   'If the context establishes an answer, set answerable=true and answer to a short phrase of at most 12 words. '
                   'Otherwise set answerable=false and answer=null. Do not explain or reconsider. '
                   'This JSON format overrides only the previous Answer: text format.')
    payload['messages'].append({'role': 'user', 'content': instruction})
    payload['response_format'] = {'type': 'json_schema', 'json_schema': {
        'name': 'truncation_recovery', 'strict': True, 'schema': SCHEMA}}
    # No truncated output is supplied back to model; max_tokens/thinking unchanged.
    return payload


def parse_retry(response):
    choices = response.get('choices') or []
    if len(choices) != 1 or choices[0].get('finish_reason') != 'stop':
        raise ValueError('Fallback did not stop normally; no further retries')
    obj = json.loads(choices[0]['message']['content'])
    if not isinstance(obj, dict) or set(obj) != {'answerable', 'answer'} or type(obj['answerable']) is not bool:
        raise ValueError('Invalid fallback object')
    if not obj['answerable']:
        if obj['answer'] is not None: raise ValueError('Inconsistent abstention')
        return 'Unknown'
    answer = obj['answer']
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 160 or len(answer.split()) > 12:
        raise ValueError('Invalid concise fallback answer')
    if '\n' in answer or '\r' in answer: raise ValueError('Multiline fallback answer')
    return answer.strip()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--request', type=Path, required=True)
    p.add_argument('--response', type=Path, required=True)
    p.add_argument('--endpoint', default='http://127.0.0.1:9999/v1')
    p.add_argument('--tokenizer-endpoint', default='http://127.0.0.1:12030', help='Same-model backend /tokenize; proxy does not expose this route')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--execute', action='store_true')
    a = p.parse_args()
    output = owned_output(a.output, [a.request.parent, a.response.parent])
    original = json.loads(a.request.read_text()); failed = json.loads(a.response.read_text())
    if not eligible(original, failed): raise ValueError('Not eligible: requires Answer: + length + exhausted output cap')
    if any(urlparse(url).hostname not in ('127.0.0.1', 'localhost', '::1') for url in (a.endpoint, a.tokenizer_endpoint)): raise ValueError('Local endpoint required')
    payload = retry_payload(original)
    if payload.get('enable_thinking') is not False or payload.get('chat_template_kwargs', {}).get('enable_thinking') is not False:
        raise ValueError('Thinking must be disabled')
    print('Eligible; planned new QA calls=1, max retries=1; ordinary request unaffected')
    if not a.execute: return
    if output.exists(): raise FileExistsError('Preserve recovery output; no automatic repeated fallback')
    output.mkdir(parents=True)
    atomic(output/'original-request.json', original); atomic(output/'original-response.json', failed)
    atomic(output/'retry-request.json', payload)
    report = {'scope': 'conditional structured fallback, not global generation protocol',
              'original_usage': failed.get('usage'), 'attempted_new_qa_calls': 0,
              'original_request_sha256': hashlib.sha256(a.request.read_bytes()).hexdigest(),
              'original_response_sha256': hashlib.sha256(a.response.read_bytes()).hexdigest(),
              'cost_scope': 'original failure plus one recovery attempt; prior historical attempts excluded',
              'quality_status': 'not evaluated; must not overwrite normal-text experiment artifacts'}
    try:
        tok = requests.post(a.tokenizer_endpoint.rstrip('/')+'/tokenize', json={
            'model': payload['model'], 'messages': payload['messages'], 'add_generation_prompt': True,
            'chat_template_kwargs': payload['chat_template_kwargs']}, timeout=30, allow_redirects=False)
        tok.raise_for_status(); count = tok.json()['count']; report['retry_input_tokens'] = count
        if count > 10000 or count + payload['max_tokens'] > 12288: raise ValueError('Input guard exceeded')
        report['attempted_new_qa_calls'] = 1
        response = requests.post(a.endpoint.rstrip('/')+'/chat/completions', json=payload, timeout=600, allow_redirects=False)
        response.raise_for_status(); body = response.json(); atomic(output/'retry-response.json', body)
        report['retry_usage'] = body.get('usage'); report['answer'] = parse_retry(body)
        report['status'] = 'fallback_protocol_success'
    except Exception as exc:
        report.update(status='failed', error=repr(exc))
    atomic(output/'recovery.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report['status'] == 'failed': raise SystemExit(1)


if __name__ == '__main__': main()
