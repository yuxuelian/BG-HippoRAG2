#!/usr/bin/env python3
"""Offline scoring + full-pipeline cost aggregation for the K-aligned main comparison.

Reads the per-method run roots of one stage, verifies that every method handed exactly K_q unique
passages (K_q = BG-HippoRAG2's count) to its final QA call, scores native answers, computes bootstrap CIs
and writes per-question cost records plus per-method x dataset summaries. Gold is read offline only.
"""
from __future__ import annotations
import argparse, ast, collections, hashlib, json, os, re
from pathlib import Path
import numpy as np

CODE = Path(__file__).resolve().parents[3]
ALL = CODE.parent
RES = 'experiment/experiment_results/aligned-main-v1'
SEALED = CODE / 'experiment/sealed/full1000-three-datasets-v1'
S2G_NAME = {'hotpotqa': 'hotpotqa', 'two_wiki': '2wiki', 'musique': 'musique'}
MAIN = ['BG-HippoRAG2', 'HippoRAG2', 'PropRAG', 'SDRAG', 'S2G-RAG']
ABL = ['ablation:neither(native5)', 'ablation:DCS-only', 'ablation:EGR-only']
ARM_OF = {'BG-HippoRAG2': 'dense-egr', 'HippoRAG2': 'native-matched', 'ablation:neither(native5)': 'native5',
          'ablation:DCS-only': 'dense', 'ablation:EGR-only': 'egr'}


def roots(ds, stage):
    r = {m: CODE / RES / ds / a / stage for m, a in ARM_OF.items()}
    r['PropRAG'] = ALL / 'baseline/PropRAG' / RES / ds / stage
    r['SDRAG'] = ALL / 'baseline/SDRAG' / RES / ds / stage
    r['S2G-RAG'] = ALL / 'baseline/S2G-RAG' / RES / S2G_NAME[ds] / stage
    return r


def norm(s):
    return ' '.join(re.sub(r'[^a-z0-9 ]', ' ', (s or '').lower()).split())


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


def chunk_id(title, text):
    return 'chunk-' + hashlib.md5((title.strip() + '\n' + text.strip()).encode()).hexdigest()


def load(d):
    out = {}
    for f in Path(d).glob('*.json'):
        x = json.loads(f.read_text())
        qid = x.get('id', x.get('query_id'))
        assert qid not in out and x.get('status') in ('success', 'ok'), (d, qid)
        out[qid] = x
    return out


def contexts(method, x, s2g_corpus):
    if method == 'PropRAG':
        return [chunk_id(*k[6:].split('\n', 1)) for k in x['qa_context_keys']]
    if method == 'S2G-RAG':
        return [chunk_id(*s2g_corpus[p]) for p in x['context_ids']]
    return list(dict.fromkeys(as_list(x['context_ids'])))


def slim(c):
    return {k: v for k, v in c.items() if k != 'events'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', required=True, choices=['smoke-100', 'full'])
    ap.add_argument('--datasets', nargs='+', default=['hotpotqa', 'two_wiki', 'musique'])
    ap.add_argument('--no-ablation', action='store_true')
    a = ap.parse_args()
    out = CODE / RES / '_aggregate' / a.stage
    out.mkdir(parents=True, exist_ok=True)
    methods = MAIN + ([] if a.no_ablation else ABL)
    metrics, cost_rows, cost_sum, violations = {}, [], {}, []
    for ds in a.datasets:
        gold = {r['id']: r for r in map(json.loads, open(SEALED / ds / 'gold-evaluation-only.jsonl'))}
        s2g_corpus = {r['id']: (r['title'], r['text']) for r in map(json.loads, open(
            ALL / f'baseline/S2G-RAG/experiment/shared/01_corpora/{S2G_NAME[ds]}/passages.jsonl'))}
        rs = roots(ds, a.stage)
        data = {m: load(rs[m] / 'items') for m in methods}
        ids = sorted(data['BG-HippoRAG2'])
        n = {'smoke-100': 100, 'full': 1000}[a.stage]
        assert len(ids) == n, (ds, len(ids))
        for m in methods:
            assert sorted(data[m]) == ids, (ds, m, 'id set differs')
        kq = {i: len(dict.fromkeys(as_list(data['BG-HippoRAG2'][i]['context_ids']))) for i in ids}
        per, rows = {}, {}
        for m in methods:
            e, f, r, ar, ctx = [], [], [], [], []
            for i in ids:
                x = data[m][i]
                g = gold[i]
                golds = g['answers'] if 'answers' in g else [g['answer']]
                e.append(em(x.get('answer') or '', golds))
                f.append(f1(x.get('answer') or '', golds))
                ev = {chunk_id(t['title'], t['text']) for t in g['gold_evidence']['evidence']}
                c = contexts(m, x, s2g_corpus)
                own = len(c)
                if m in ABL:  # own K; coverage uses the BG budget as prefix, never padded
                    c = c[:kq[i]]
                if m in MAIN and len(c) != kq[i]:
                    violations.append({'dataset': ds, 'method': m, 'id': i, 'k': kq[i], 'got': len(c)})
                r.append(len(set(c) & ev) / len(ev))
                ar.append(float(ev <= set(c)))
                ctx.append(own)
                cost_rows.append({'dataset': ds, 'method': m, 'id': i, 'budget_k': kq[i], 'final_qa_contexts': own,
                                  'cost': slim(x['cost'])})
            per[m] = (np.array(e), np.array(f))
            rows[m] = {'em': 100 * np.mean(e), 'f1': 100 * np.mean(f), 'r_match': 100 * np.mean(r),
                       'ar_match': 100 * np.mean(ar), 'final_qa_contexts_mean': float(np.mean(ctx))}
            recs = [data[m][i]['cost'] for i in ids]
            tot = {'questions': n, 'embedding': {'calls': 0, 'input_tokens': 0}, 'reranker': {'calls': 0, 'input_tokens': 0},
                   'llm': {'calls': 0, 'input_tokens': 0, 'output_tokens': 0}, 'external': {}}
            for rc in recs:
                for k in ('embedding', 'reranker'):
                    for fld in ('calls', 'input_tokens'):
                        tot[k][fld] += rc[k][fld]
                for fld in ('calls', 'input_tokens', 'output_tokens'):
                    tot['llm'][fld] += rc['llm'][fld]
                for name, v in rc.get('external', {}).items():
                    b = tot['external'].setdefault(name, {'calls': 0, 'input_tokens': 0, 'output_tokens': 0})
                    for fld in b:
                        b[fld] += v[fld]
            tot['per_question_mean'] = {
                'embedding': {k: v / n for k, v in tot['embedding'].items()}, 'reranker': {k: v / n for k, v in tot['reranker'].items()},
                'llm': {k: v / n for k, v in tot['llm'].items()},
                'external': {nm: {k: v / n for k, v in b.items()} for nm, b in tot['external'].items()}}
            cost_sum.setdefault(ds, {})[m] = tot
        idx = np.random.default_rng(42).integers(0, n, (10000, n))
        paired = {}
        be, bf = per['BG-HippoRAG2']
        for m in methods:
            if m == 'BG-HippoRAG2':
                continue
            oe, of = per[m]
            de, df = (be - oe)[idx].mean(1) * 100, (bf - of)[idx].mean(1) * 100
            paired[m] = {'delta_em': 100 * float((be - oe).mean()), 'delta_f1': 100 * float((bf - of).mean()),
                         'delta_em_ci': np.percentile(de, [2.5, 97.5]).tolist(), 'delta_f1_ci': np.percentile(df, [2.5, 97.5]).tolist()}
        # drift of the re-run BG answers against the sealed full run on the same questions
        old = load(SEALED / ds / 'runs/dense-egr/full/items')
        same = sum(norm(old[i]['answer']) == norm(data['BG-HippoRAG2'][i]['answer']) for i in ids)
        oe_old = np.mean([em(old[i]['answer'], gold[i].get('answers', [gold[i].get('answer')])) for i in ids]) * 100
        of_old = np.mean([f1(old[i]['answer'], gold[i].get('answers', [gold[i].get('answer')])) for i in ids]) * 100
        metrics[ds] = {'rows': rows, 'paired_bg_vs': paired,
                       'bg_rerun_vs_sealed': {'same_normalized_answer': same, 'n': n, 'sealed_em': oe_old, 'sealed_f1': of_old}}
    assert not violations, f'{len(violations)} alignment violations, e.g. {violations[:3]}'
    (out / 'metrics.json').write_text(json.dumps({'stage': a.stage, 'bootstrap': {'resamples': 10000, 'seed': 42},
                                                  'datasets': metrics}, ensure_ascii=False, indent=2) + '\n')
    (out / 'cost-summary.json').write_text(json.dumps({'stage': a.stage, 'scope': 'full online pipeline; offline index build excluded',
                                                       'datasets': cost_sum}, ensure_ascii=False, indent=2) + '\n')
    with (out / 'cost-per-question.jsonl').open('w') as fh:
        for r in cost_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    for ds, v in metrics.items():
        print('##', ds, f"(BG rerun vs sealed: same answer {v['bg_rerun_vs_sealed']['same_normalized_answer']}/{v['bg_rerun_vs_sealed']['n']}, "
              f"sealed EM {v['bg_rerun_vs_sealed']['sealed_em']:.1f} F1 {v['bg_rerun_vs_sealed']['sealed_f1']:.1f})")
        for m, x in v['rows'].items():
            print(f"  {m:28s} EM {x['em']:.1f} F1 {x['f1']:.1f} R {x['r_match']:.1f} AR {x['ar_match']:.1f} ctx {x['final_qa_contexts_mean']:.2f}")
        c = cost_sum[ds]
        for m in methods:
            t = c[m]
            print(f"  cost {m:26s} emb {t['embedding']['calls']}/{t['embedding']['input_tokens']}  rer {t['reranker']['calls']}/{t['reranker']['input_tokens']}  "
                  f"llm {t['llm']['calls']}/{t['llm']['input_tokens']}/{t['llm']['output_tokens']}  ext {t['external']}")


if __name__ == '__main__':
    main()
