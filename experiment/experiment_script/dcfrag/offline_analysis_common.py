"""Dependency-light offline utilities. Gold never belongs in runtime input."""
import hashlib
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATASETS = ('hotpotqa', 'two_wiki', 'musique')


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def load_jsonl(path):
    with Path(path).open(encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def mean(xs):
    return statistics.mean(xs) if xs else None


def gold(dataset):
    path = ROOT / 'experiment/shared/00_1000_query' / f'{dataset}.official_gold_evidence.jsonl'
    result = {}
    for row in load_jsonl(path):
        block = row.get('gold_evidence') or row.get('official_evidence') or {}
        result[row['id']] = {'chunk-' + hashlib.md5(f"{e['title']}\n{e['text']}".encode()).hexdigest() for e in block.get('evidence', [])}
    return result


def evidence(keys, gold_keys):
    selected = set(keys); hits = len(selected & gold_keys)
    return {'evidence_recall': hits / len(gold_keys) if gold_keys else None,
            'fcr': int(gold_keys <= selected) if gold_keys else None,
            'evidence_precision': hits / len(selected) if selected else 0.,
            'unique_count': len(selected), 'gold_hits': hits, 'gold_count': len(gold_keys)}


def aggregate_evidence(rows):
    return {key: mean([r[key] for r in rows if r[key] is not None]) for key in ('evidence_recall', 'fcr', 'evidence_precision', 'unique_count', 'gold_hits')}


def read_results(run_dir):
    run_dir = Path(run_dir)
    contract = load_json(run_dir / 'run-contract.json')
    canonical = load_jsonl(contract['runtime_input'])[:contract['limit']]
    ids = [r['id'] for r in canonical]
    if len(ids) != contract['limit'] or len(set(ids)) != len(ids):
        raise ValueError('Canonical count/uniqueness mismatch')
    rows = []
    for qid in ids:
        row = load_json(run_dir / 'results' / f'{qid}.json')
        if row.get('status') != 'completed' or row.get('query_id') != qid:
            raise ValueError(f'Invalid success artifact: {qid}')
        rows.append(row)
    extras = {p.stem for p in (run_dir / 'results').glob('*.json')} - set(ids)
    if extras:
        raise ValueError('Unexpected result IDs outside canonical input')
    return rows, contract


def final_keys(row):
    return row.get('final_context_passage_keys', row.get('sef_filtered_passage_keys', row['merged_passage_keys']))


def hop(qid):
    prefix = qid.split('__')[0]
    if prefix.startswith(('2hop', '3hop', '4hop')):
        return int(prefix[0])
    raise ValueError(f'Unknown MuSiQue hop: {qid}')


def write_outputs(output, summary, rows):
    output = Path(output)
    if output.exists():
        raise FileExistsError(f'Preserve old analysis: choose a new output directory: {output}')
    output.mkdir(parents=True)
    (output / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'per-query.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')


def qa_metrics(run_dir, runtime_ids):
    rows = load_jsonl(Path(run_dir) / 'per-query-metrics.jsonl')
    if len(rows) != len({r['query_id'] for r in rows}):
        raise ValueError('Duplicate offline query metrics')
    result = {r['query_id']: r for r in rows}
    if set(result) != set(runtime_ids):
        raise ValueError('Offline score IDs differ from runtime IDs')
    return result
