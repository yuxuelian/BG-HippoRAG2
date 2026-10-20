"""Re-decompose questions with one frozen protocol (Gold-blind, cached).

Uses the versioned template in src/hipporag/decomposition_prompt.py and stores
request/response plus SHA-256 per item, so the paper can cite one protocol and
publish a verifiable cache. Defaults match the recorded experiment model.

Non-loopback endpoints require explicit --approve-calls N when the number of new
items exceeds 20.
"""
import argparse, hashlib, json, os, time
from pathlib import Path
from string import Template

from common import OUTPUT, atomic


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--runtime', type=Path, required=True, help='question-only runtime JSONL')
    p.add_argument('--output', type=Path, required=True, help='output directory for plans + cache')
    p.add_argument('--dataset', required=True)
    p.add_argument('--model', default='deepseek-v4.1-flash-1017')
    p.add_argument('--base-url', default='https://api.deepseek.com/v1')
    p.add_argument('--api-key-env', default='DS_API_KEY')
    p.add_argument('--approve-calls', type=int, default=0)
    p.add_argument('--limit', type=int)
    a = p.parse_args()

    from urllib.parse import urlparse
    host = urlparse(a.base_url).hostname
    rows = [json.loads(l) for l in a.runtime.read_text().splitlines() if l.strip()]
    if a.limit: rows = rows[:a.limit]
    if len({r['id'] for r in rows}) != len(rows): raise ValueError('duplicate ids')
    out = a.output; out.resolve().relative_to(OUTPUT.resolve())
    cache = out / 'cache'; plans = out / 'plans'
    todo = [r for r in rows if not (plans / (r['id'] + '.json')).is_file()]
    if host not in ('127.0.0.1', 'localhost', '::1') and len(todo) > 20 and a.approve_calls < len(todo):
        raise SystemExit(f'non-loopback batch needs --approve-calls {len(todo)} (new items: {len(todo)})')

    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
    from hipporag.decomposition_prompt import decomposition_messages, PROMPT_VERSION
    template = Path(__file__).resolve().parents[3] / 'src/hipporag/decomposition_prompt.py'

    if todo:
        from openai import OpenAI
        key = os.environ.get(a.api_key_env)
        if not key: raise SystemExit(f'missing {a.api_key_env}')
        client = OpenAI(base_url=a.base_url, api_key=key)
        for row in todo:
            messages = decomposition_messages(row['question'])
            resp = client.chat.completions.create(model=a.model, messages=messages, temperature=0)
            raw = resp.choices[0].message.content
            usage = resp.usage.model_dump() if resp.usage else None
            atomic(cache / (row['id'] + '.json'), {'request': {'model': a.model, 'messages': messages, 'temperature': 0},
                                                   'raw': raw, 'usage': usage, 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
            payload = raw[raw.find('{'):raw.rfind('}') + 1]
            sub = json.loads(payload)['subquestions']
            if not (1 <= len(sub) <= 4) or len(set(sub)) != len(sub): raise ValueError(f'bad decomposition: {row["id"]}')
            atomic(plans / (row['id'] + '.json'), {'id': row['id'], 'dataset': a.dataset, 'question': row['question'],
                                                   'decomposed_questions': sub,
                                                   'decomposition_metadata': {'model': a.model, 'base_url': a.base_url,
                                                                              'prompt_version': PROMPT_VERSION,
                                                                              'prompt_sha256': sha(template)}})
    index = {r['question']: json.loads((plans / (r['id'] + '.json')).read_text())['decomposed_questions'] for r in rows}
    atomic(out / 'subqueries.json', index)
    atomic(out / 'manifest.json', {'schema': 'decomposition-v2', 'dataset': a.dataset, 'model': a.model,
                                   'prompt_version': PROMPT_VERSION, 'prompt_sha256': sha(template),
                                   'count': len(rows), 'new_calls': len(todo), 'temperature': 0,
                                   'gold_used': False, 'runtime_sha256': sha(a.runtime)})
    print(json.dumps({'count': len(rows), 'new_calls': len(todo), 'prompt_version': PROMPT_VERSION,
                      'model': a.model, 'subqueries': str(out / 'subqueries.json')}, indent=2))


if __name__ == '__main__':
    main()
