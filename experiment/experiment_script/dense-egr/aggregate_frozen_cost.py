"""Aggregate frozen-start ablations and instrumented cost runs into table rows.

Reads existing artifacts only; no model calls. Prints markdown rows and writes JSON.
"""
import argparse, hashlib, json, statistics
from pathlib import Path
from common import OUTPUT, atomic
from score_smoke import em, f1, md5

GOLD = Path(__file__).resolve().parents[3] / 'experiment/shared/00_1000_query'
DATASETS = ('hotpotqa', 'two_wiki', 'musique')
ARMS = ('egr-no-retrieval', 'egr-no-verifier', 'always-repair', 'bridgegate')
COST_ARMS = (('native5', 'native'), ('dense', 'dense'), ('egr', 'egr'), ('dense-egr', 'bridgegate'))


def load_gold(dataset):
    return {json.loads(l)['id']: json.loads(l) for l in (GOLD / f'{dataset}.official_gold_evidence.jsonl').read_text().splitlines()}


def read_items(root, dataset):
    items = [json.loads(p.read_text()) for p in (root / dataset / 'smoke-100' / 'items').glob('*.json')]
    if len(items) != 100:
        raise ValueError(f'incomplete run: {root}/{dataset}')
    return items


def frozen_table(root):
    rows = []
    for dataset in DATASETS:
        gold = load_gold(dataset)
        native = {json.loads(p.read_text())['id']: json.loads(p.read_text()) for p in (OUTPUT / 'same-evidence/run-v1' / dataset / 'smoke-100/items').glob('*.json')}
        arms = {'native': native, 'egr': native}
        for arm in ARMS:
            arms[arm] = {x['id']: x for x in read_items(OUTPUT / 'same-evidence' / f'frozen-{arm}', dataset)}
        for name, items in arms.items():
            ids = sorted(items)
            e = statistics.mean(em(items[i][('baseline_answer' if name == 'native' else 'answer')], gold[i]['answers']) for i in ids)
            f = statistics.mean(f1(items[i][('baseline_answer' if name == 'native' else 'answer')], gold[i]['answers']) for i in ids)
            fcr = statistics.mean(float({md5(v['title'], v['text']) for v in gold[i]['gold_evidence']['evidence']} <= set(items[i]['context_ids'])) for i in ids)
            final_k = statistics.mean(len(items[i]['context_ids']) for i in ids)
            init_k = statistics.mean(len(items[i]['initial_context_ids']) for i in ids)
            rows.append({'dataset': dataset, 'arm': name, 'em': e, 'f1': f, 'fcr_final': fcr,
                         'initial_k': init_k, 'final_k': final_k})
    return rows


def cost_table(run_id):
    rows = []
    for dataset in DATASETS:
        gold = load_gold(dataset)
        for arm, label in COST_ARMS:
            root = OUTPUT / run_id / dataset / arm / 'smoke-100'
            manifest = json.loads((root / 'run-manifest.json').read_text())
            if manifest.get('status') != 'complete' or manifest.get('completed') != 100:
                raise ValueError(f'incomplete cost run: {dataset}/{arm}')
            items = [json.loads(p.read_text()) for p in (root / 'items').glob('*.json')]
            costs = [i.get('cost') or {} for i in items]
            def total(key):
                vals = [c.get(key) for c in costs if isinstance(c.get(key), (int, float))]
                return round(sum(vals), 3) if vals else None
            wall = sorted(i['elapsed_seconds'] for i in items)
            rows.append({'dataset': dataset, 'arm': label,
                         'em': statistics.mean(em(i['answer'], gold[i['id']]['answers']) for i in items),
                         'qa_calls': manifest['qa_usage']['attempted'],
                         'qa_in': manifest['qa_usage']['prompt_tokens'],
                         'qa_out': manifest['qa_usage']['completion_tokens'],
                         'factfilter_calls': (manifest.get('retrieval_usage') or {}).get('attempted'),
                         'retrieve_calls': total('retrieve_calls'),
                         'retrieve_s': total('retrieve_seconds'),
                         'dense_calls': total('dense_retrieval_calls'),
                         'dense_s': total('dense_retrieval_seconds'),
                         'rerank_calls': total('reranker_calls'),
                         'rerank_s': total('rerank_seconds'),
                         'embed_calls': total('embedding_calls'),
                         'embed_s': total('embedding_seconds'),
                         'qa_s': total('qa_seconds'),
                         'initial_k': round(statistics.mean(len(i['initial_context_ids']) for i in items), 2),
                         'final_k': round(statistics.mean(len(i['context_ids']) for i in items), 2),
                         'p95_wall_s': round(wall[94], 1)})
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--name', required=True)
    p.add_argument('--cost-run', default='smoke100-cost-v1')
    a = p.parse_args()
    out = {'frozen': frozen_table(None), 'cost': cost_table(a.cost_run)}
    path = OUTPUT / 'paper' / a.name / 'frozen-cost.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    assert not path.exists()
    atomic(path, out)
    for r in out['frozen']:
        print(f"| {r['dataset']} & {r['arm']} & {r['em']*100:.1f} & {r['f1']*100:.1f} & {r['fcr_final']*100:.1f} & {r['initial_k']:.2f} & {r['final_k']:.2f} |")
    print()
    for r in out['cost']:
        print(f"| {r['dataset']} & {r['arm']} & {r['em']*100:.1f} & {r['qa_calls']} & {r['qa_in']/1000:.1f}k & {r['qa_out']/1000:.1f}k & {r['dense_calls']} & {r['dense_s']} & {r['rerank_calls']} & {r['rerank_s']} & {r['final_k']:.2f} & {r['p95_wall_s']} |")
    print('wrote', path)


if __name__ == '__main__':
    main()
