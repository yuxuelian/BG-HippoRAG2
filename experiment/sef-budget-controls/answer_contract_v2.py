"""Opt-in concise answer protocol. Never extract a partial answer from length."""
import re

SYSTEM = (
    'Use only the supplied context to answer the question. '
    'Return exactly one line in this format: Answer: <short answer>. '
    'The answer must be at most 12 words and contain only a name, place, number, or short phrase. '
    'If the context does not establish the answer, the only allowed response is Answer: Unknown '
    '(do not append a period or any explanation to Unknown). '
    'Do not use external knowledge. Do not explain, reconsider, correct yourself, '
    'include notes or parentheses explaining uncertainty, or discuss the instructions. '
    'After the answer, end your response immediately. '
    'Examples of the entire allowed response: Answer: Paris | Answer: 1984 | Answer: Unknown. '
    'The separators in these examples are not part of the response. '
    'An invalid response is Answer: Unknown (not stated in context). Never produce this invalid form.'
)


def extract_answer(text, metadata):
    if metadata.get('finish_reason') != 'stop':
        raise ValueError('v2 requires normal stop; truncated responses are never successes')
    value = (text or '').strip()
    if not re.fullmatch(r'Answer:\s*\S[^\r\n]*', value):
        raise ValueError('v2 requires exactly one Answer: line')
    answer = value.split(':', 1)[1].strip()
    if len(answer.split()) > 12 or len(answer) > 512:
        raise ValueError('v2 answer exceeds concise budget')
    if answer.lower().startswith('unknown') and answer != 'Unknown':
        raise ValueError('v2 abstention must be exactly Unknown')
    if any(tag in answer.lower() for tag in ('<think', '</think', 'answer:', 'final answer:')):
        raise ValueError('v2 answer contains reasoning or nested answer fields')
    return answer, 'concise_answer_contract_v2'
