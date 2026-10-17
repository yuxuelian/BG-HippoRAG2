"""Gold-blind consumer for enriched question JSONL. Never imports an API client."""
import json
from pathlib import Path

FIELD = 'decomposed_questions'

def validate_decomposition(value, question):
    return (isinstance(value, list) and 1 <= len(value) <= 4
            and all(isinstance(q, str) and q.strip() and len(q) <= 500 for q in value)
            and len({q.strip().casefold() for q in value}) == len(value)
            and question.strip().casefold() not in {q.strip().casefold() for q in value})

def load_runtime_questions(path, *, allow_missing=False):
    """Project only id/question/array: never forward answers/contexts/Gold metadata."""
    records = []
    seen = set()
    for line in Path(path).read_text().splitlines():
        row = json.loads(line)
        if row['id'] in seen:
            raise ValueError('Duplicate question ID')
        seen.add(row['id'])
        value = row.get(FIELD)
        if not validate_decomposition(value, row['question']):
            if not allow_missing:
                raise ValueError('Missing/invalid offline decomposition: ' + row['id'])
            value = None
        records.append({'id': row['id'], 'question': row['question'], FIELD: value})
    return records

def answer_offline(engine, item, initial):
    value = item.get(FIELD)
    if not validate_decomposition(value, item['question']):
        raise ValueError('Offline decomposition required; no live planner fallback')
    return engine.run(item['question'], initial, decomposed_questions=value)
