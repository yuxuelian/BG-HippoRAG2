#!/usr/bin/env python3
"""Score every method on its own full-pipeline answer (no shared re-reader).

EM/F1 use each method's native final answer. R@Match/AR@Match use the evidence
each method's own answer step actually consumed, deduplicated and truncated to
the per-question BG-HippoRAG2 final context count; no padding from deeper pools.
Gold is read offline only.
"""
from __future__ import annotations
import ast, collections, hashlib, json, os, re
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / 'experiment'
SEALED = EXP / 'sealed/full1000-three-datasets-v1'
BASE = ROOT.parent / 'baseline'
OUTPUT = EXP / 'experiment_results/dense-egr/native-main-v1'
PROP = BASE / 'PropRAG/experiment/experiment_results/bg-index-6ad7993/full-approved/{ds}/items'
SDRAG = BASE / 'SDRAG/experiment/experiment_results/sdraq-bg-qwen-bge-v6/{ds}/full/items'
S2G = BASE / 'S2G-RAG/experiment/experiment_results/S2G-Qwen-Judge/directfull-20261030T102946Z/{d2}/full/items'
S2G_CORPUS = BASE / 'S2G-RAG/experiment/shared/01_corpora/{d2}/passages.jsonl'
ORIGQ = EXP / 'experiment_results/dense-egr/original-query-matched-v1/{ds}/full/items'
DATASETS = {'hotpotqa': 'hotpotqa', 'two_wiki': '2wiki', 'musique': 'musique'}
PROP_QA_TOP_K = 10


def norm(s):
    s = re.sub(r'[^a-z0-9 ]', ' ', (s or '').lower())
    return ' '.join(s.split())


def em(p, golds):
    return max(float(norm(p) == norm(g)) for g in golds)


def f1(p, golds):
    best = 0.0
    for g in golds:
        a, b = norm(p).split(), norm(g).split()
        n = sum((collections.Counter(a) & collections.Counter(b)).values())
        if n:
            pr, rc = n / len(a), n / len(b)
            best = max(best, 2 * pr * rc / (pr + rc))
    return best


def as_list(x):
    return x if isinstance(x, list) else ast.literal_eval(x)


def load(d):
    out = {}
    for f in Path(d).glob('*.json'):
        x = json.loads(f.read_text())
        qid = x.get('id', x.get('query_id'))
        assert qid not in out
        out[qid] = x
    return out


def chunk_id(title, text):
    return 'chunk-' + hashlib.md5((title.strip() + '\n' + text.strip()).encode()).hexdigest()


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    os.replace(tmp, path)


def native_evidence(method, item, s2g_corpus):
    if method in ('HippoRAG2-Match', 'BG-HippoRAG2', 'SDRAG') or method.startswith('ablation:'):
        return list(dict.fromkeys(as_list(item['context_ids'])))
    if method == 'PropRAG':
        keys = list(dict.fromkeys(item['retrieved_passage_keys']))[:PROP_QA_TOP_K]
        return [chunk_id(*k[6:].split('\n', 1)) for k in keys]
    if method == 'S2G-RAG':
        sel = []
        for turn in item['turns']:
            for r in turn.get('selected_sentences', []):
                if r['sentence_ids'] and r['passage_id'] not in sel:
                    sel.append(r['passage_id'])
        return [chunk_id(*s2g_corpus[p]) for p in sel]
    raise ValueError(method)


def main():
    rng_seed = 42
    report = {}
    for ds, d2 in DATASETS.items():
        root = SEALED / ds
        gold = {r['id']: r for r in map(json.loads, open(root / 'gold-evaluation-only.jsonl'))}
        ids = list(gold)
        s2g_corpus = {r['id']: (r['title'], r['text']) for r in map(json.loads, open(str(S2G_CORPUS).format(d2=d2)))}
        bg = load(root / 'runs/dense-egr/full/items')
        sources = {
            'HippoRAG2-Match': load(root / 'runs/native-matched/full/items'),
            'PropRAG': load(str(PROP).format(ds=ds)),
            'SDRAG': load(str(SDRAG).format(ds=ds)),
            'S2G-RAG': load(str(S2G).format(d2=d2)),
            'BG-HippoRAG2': bg,
            'ablation:DCS-only': load(root / 'runs/dense/full/items'),
            'ablation:EGR-only': load(root / 'runs/egr/full/items'),
            'ablation:EGR-no-retrieval': load(root / 'runs/egr-no-retrieval/full/items'),
            'ablation:paired': load(root / 'paired/full/items'),
            'ablation:original-query': load(str(ORIGQ).format(ds=ds)),
        }
        rows, per = {}, {}
        for method, items in sources.items():
            assert set(ids) <= set(items), method
            e, f, r, ar, ctx = [], [], [], [], []
            for i in ids:
                x = items[i]
                golds = gold[i]['answers'] if 'answers' in gold[i] else [gold[i]['answer']]
                e.append(em(x.get('answer') or '', golds))
                f.append(f1(x.get('answer') or '', golds))
                ev = {chunk_id(g['title'], g['text']) for g in gold[i]['gold_evidence']['evidence']}
                k = len(dict.fromkeys(as_list(bg[i]['context_ids'])))
                got = native_evidence(method, x, s2g_corpus)
                c = set(got[:k])
                r.append(len(c & ev) / len(ev))
                ar.append(float(ev <= c))
                ctx.append(len(got))
            per[method] = (np.array(e), np.array(f))
            rows[method] = {'em': 100 * np.mean(e), 'f1': 100 * np.mean(f), 'r_match': 100 * np.mean(r),
                            'ar_match': 100 * np.mean(ar), 'native_contexts_mean': float(np.mean(ctx))}
        idx = np.random.default_rng(rng_seed).integers(0, len(ids), (10000, len(ids)))
        paired = {}
        be, bf = per['BG-HippoRAG2']
        for m in ('HippoRAG2-Match', 'PropRAG', 'SDRAG', 'S2G-RAG'):
            oe, of = per[m]
            de, df = (be - oe)[idx].mean(1) * 100, (bf - of)[idx].mean(1) * 100
            paired[m] = {'delta_em': 100 * float((be - oe).mean()), 'delta_f1': 100 * float((bf - of).mean()),
                         'delta_em_ci': np.percentile(de, [2.5, 97.5]).tolist(),
                         'delta_f1_ci': np.percentile(df, [2.5, 97.5]).tolist()}
        report[ds] = {'rows': rows, 'paired_bg_vs': paired}
    atomic(OUTPUT / 'native-main.json', {'schema': 'native-main-v1', 'answers': 'each method native full-pipeline answer',
                                         'budget': 'per-question BG-HippoRAG2 final unique context count; native evidence only, no padding',
                                         'bootstrap': {'resamples': 10000, 'seed': rng_seed}, 'gold_access': 'offline_only',
                                         'datasets': report})
    for ds, v in report.items():
        print('##', ds)
        for m, x in v['rows'].items():
            print(f"  {m:28s} EM {x['em']:.2f} F1 {x['f1']:.2f} R {x['r_match']:.3f} AR {x['ar_match']:.2f} ctx {x['native_contexts_mean']:.2f}")
        for m, x in v['paired_bg_vs'].items():
            print(f"  BG-{m:16s} dEM {x['delta_em']:.2f} {['%.2f' % c for c in x['delta_em_ci']]} dF1 {x['delta_f1']:.3f} {['%.2f' % c for c in x['delta_f1_ci']]}")


if __name__ == '__main__':
    main()
