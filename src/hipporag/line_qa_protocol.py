"""Small line-based model output contract; storage remains structured JSON."""

ANSWER_INSTRUCTION = '''Output exactly three lines, one field per line, without JSON, markdown, reasoning or extra lines:
Answer: <short answer, at most 40 words; use Unknown only when evidence is insufficient>
Answerable: <yes or no>
Evidence: <comma-separated passage IDs; use none when no supporting passage is available>
A supported negative answer is Answer: No with Answerable: yes. Unknown is not a negative answer.
'''
SEED_INSTRUCTION = 'Output exactly one line: Query: <one short self-contained search query>. No JSON, reasoning, or extra lines.'

class LineProtocolError(ValueError):
    pass


def fields(raw, expected):
    if not isinstance(raw, str) or len(raw) > 8192:
        raise LineProtocolError('Invalid line response')
    lines = [line.strip() for line in raw.strip().splitlines() if line.strip()]
    if len(lines) != len(expected):
        raise LineProtocolError('Unexpected line count')
    result = {}
    for line, name in zip(lines, expected):
        label, sep, value = line.partition(':')
        if not sep or label.strip().casefold() != name.casefold() or not value.strip():
            raise LineProtocolError('Missing, duplicate or out-of-order field: ' + name)
        result[name] = value.strip()
    if any('<think' in value.lower() or '</think' in value.lower() for value in result.values()):
        raise LineProtocolError('Visible reasoning is not an answer')
    return result


def parse_answer(raw):
    data = fields(raw, ('Answer', 'Answerable', 'Evidence'))
    flag = data['Answerable'].casefold()
    if flag not in ('yes', 'no'):
        raise LineProtocolError('Answerable must be yes or no')
    answer = data['Answer']
    if flag == 'yes' and (len(answer) > 512 or len(answer.split()) > 40):
        raise LineProtocolError('Answer is not concise')
    ids = [] if data['Evidence'].casefold() == 'none' else [x.strip() for x in data['Evidence'].split(',')]
    if any(not x or any(c.isspace() for c in x) for x in ids):
        raise LineProtocolError('Invalid evidence field')
    if flag == 'yes' and (answer.casefold() == 'unknown' or not ids):
        raise LineProtocolError('Success requires an answer and evidence')
    # Explicit abstention is authoritative. Never promote stray explanatory text
    # to an answer; raw transport response remains available in the trace.
    return {'answerable': flag == 'yes', 'answer': answer if flag == 'yes' else None,
            'evidence_ids': list(dict.fromkeys(ids))}


def parse_seed(raw):
    query = fields(raw, ('Query',))['Query']
    if len(query) > 512:
        raise LineProtocolError('Query too long')
    return {'query_seed': query}
