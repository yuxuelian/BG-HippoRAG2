"""One automatic structured recovery for verified output-budget exhaustion."""
import hashlib
import json
import requests


def request_with_conditional_recovery(api_base, payload, timeout=600):
    """Return answer content, metadata, protocol, provenance. Never recursively retries."""
    response = requests.post(api_base.rstrip('/') + '/chat/completions', json=payload, timeout=timeout)
    response.raise_for_status()
    original = response.json(); choice = original['choices'][0]
    content = choice['message'].get('content') or ''
    usage = original.get('usage') or {}; finish = choice.get('finish_reason')
    eligible = (finish == 'length' and content.lstrip().lower().startswith('answer:')
                and isinstance(usage.get('completion_tokens'), int)
                and usage['completion_tokens'] >= payload['max_tokens'])
    if not eligible:
        return original, {'used': False}
    recovery = json.loads(json.dumps(payload))
    recovery['messages'].append({'role': 'user', 'content': (
        'Formatting recovery only: return JSON with exactly answerable and answer. '
        'Use only supplied context. If answerable, answer is a concise phrase of at most 12 words. '
        'If not answerable, answerable=false and answer=null. No explanation.')})
    recovery['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'answer_recovery', 'strict': True, 'schema': {
        'type': 'object', 'properties': {'answerable': {'type': 'boolean'}, 'answer': {'anyOf': [{'type': 'string', 'maxLength': 160}, {'type': 'null'}]}},
        'required': ['answerable', 'answer'], 'additionalProperties': False}}}
    retried = requests.post(api_base.rstrip('/') + '/chat/completions', json=recovery, timeout=timeout)
    retried.raise_for_status(); body = retried.json(); rc = body['choices'][0]
    if rc.get('finish_reason') != 'stop':
        raise ValueError('conditional recovery did not stop normally')
    obj = json.loads(rc['message']['content'])
    if set(obj) != {'answerable', 'answer'} or type(obj['answerable']) is not bool:
        raise ValueError('conditional recovery schema invalid')
    if obj['answerable']:
        if not isinstance(obj['answer'], str) or not obj['answer'].strip() or len(obj['answer'].split()) > 12:
            raise ValueError('conditional recovery answer invalid')
        answer = obj['answer'].strip()
    else:
        if obj['answer'] is not None: raise ValueError('conditional recovery abstention invalid')
        answer = 'Unknown'
    # Synthetic normal-stop response preserves established extraction call sites.
    body['choices'][0]['message']['content'] = 'Answer: ' + answer
    return body, {'used': True, 'trigger': 'answer_prefix_length_output_cap', 'original_usage': usage,
                  'recovery_usage': body.get('usage') or {}, 'original_response_sha256': hashlib.sha256(json.dumps(original,sort_keys=True).encode()).hexdigest()}
