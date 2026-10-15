"""One formatting-only recovery of a saved capped response; no Gold or answer selection."""
import json


def recovery_payload(payload, body):
    choice = body['choices'][0]
    content = choice['message'].get('content') or ''
    usage = body.get('usage') or {}
    if not (choice.get('finish_reason') == 'length' and content.lstrip().lower().startswith('answer:')
            and isinstance(usage.get('completion_tokens'), int)
            and usage['completion_tokens'] >= payload['max_tokens']):
        raise ValueError('Response is not eligible for capped-output formatting recovery')
    result = json.loads(json.dumps(payload))
    result['messages'].append({'role': 'user', 'content':
        'Formatting recovery only: return JSON with exactly answerable and answer. '
        'Use only supplied context. If answerable, answer is a concise phrase of at most 12 words. '
        'If not answerable, answerable=false and answer=null. No explanation.'})
    result['response_format'] = {'type': 'json_schema', 'json_schema': {
        'name': 'answer_recovery', 'strict': True, 'schema': {
            'type': 'object', 'properties': {'answerable': {'type': 'boolean'},
            'answer': {'anyOf': [{'type': 'string', 'maxLength': 160}, {'type': 'null'}]}},
            'required': ['answerable', 'answer'], 'additionalProperties': False}}}
    return result


def parse_recovery(body):
    choice = body['choices'][0]
    if choice.get('finish_reason') != 'stop': raise ValueError('Recovery did not stop normally')
    obj = json.loads(choice['message']['content'])
    if set(obj) != {'answerable', 'answer'} or type(obj['answerable']) is not bool:
        raise ValueError('Recovery schema mismatch')
    if not obj['answerable']:
        if obj['answer'] is not None: raise ValueError('Invalid abstention')
        return 'Unknown'
    answer = obj['answer']
    if not isinstance(answer, str) or not answer.strip() or len(answer.split()) > 12 or len(answer) > 160:
        raise ValueError('Invalid recovery answer')
    return answer.strip()
