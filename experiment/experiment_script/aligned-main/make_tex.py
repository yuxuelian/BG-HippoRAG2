#!/usr/bin/env python3
"""Render LaTeX table bodies and prose numbers from the aggregated K-aligned results."""
import argparse, json
from pathlib import Path

CODE = Path(__file__).resolve().parents[3]
AGG = CODE / 'experiment/experiment_results/aligned-main-v1/_aggregate'
DS = ['hotpotqa', 'two_wiki', 'musique']
LABEL = {'HippoRAG2': 'HippoRAG2（Match）', 'PropRAG': 'PropRAG~\\cite{wang2025proprag}',
         'SDRAG': 'SDRAG（无LoRA适配）~\\cite{wang2026sdrag}', 'S2G-RAG': 'S2G-RAG（Qwen适配）~\\cite{li2026s2grag}',
         'BG-HippoRAG2': '\\proposed{}', 'ablation:neither(native5)': 'DCS与EGR均关闭（Native5）',
         'ablation:DCS-only': 'DCS only', 'ablation:EGR-only': 'EGR only'}


def fmt(v, best, bold):
    s = f'{v:.2f}'
    return f'\\textbf{{{s}}}' if bold and abs(v - best) < 1e-9 else s


def acc_rows(rows, order, bold_rows):
    out = []
    for m in order:
        cells = []
        for ds in DS:
            for k in ('em', 'f1', 'r_match', 'ar_match'):
                best = max(rows[ds][r][k] for r in bold_rows)
                cells.append(fmt(rows[ds][m][k], round(best, 12), m in bold_rows))
        out.append(f'            {LABEL[m]} & ' + ' & '.join(cells) + ' \\\\')
    return out


def cost_cells(t, key):
    p = t['per_question_mean']
    e = p['embedding']; r = p['reranker']; l = p['llm']
    return [f"{e['calls']:.2f}", f"{e['input_tokens']:.0f}", f"{r['calls']:.2f}", f"{r['input_tokens']/1000:.2f}k",
            f"{l['calls']:.2f}", f"{l['input_tokens']/1000:.2f}k", f"{l['output_tokens']/1000:.2f}k"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', default='full')
    a = ap.parse_args()
    d = AGG / a.stage
    met = json.loads((d / 'metrics.json').read_text())['datasets']
    cost = json.loads((d / 'cost-summary.json').read_text())['datasets']
    rows = {ds: met[ds]['rows'] for ds in DS}
    out = ['% main table body']
    main_order = ['HippoRAG2', 'PropRAG', 'SDRAG', 'S2G-RAG']
    out += acc_rows(rows, main_order, main_order + ['BG-HippoRAG2'])
    out += ['            \\midrule'] + acc_rows(rows, ['BG-HippoRAG2'], main_order + ['BG-HippoRAG2'])
    out += ['', '% ablation body (rerun family)']
    abl = ['ablation:neither(native5)', 'ablation:DCS-only', 'ablation:EGR-only', 'BG-HippoRAG2']
    out += acc_rows(rows, abl, abl)
    out += ['', '% cost body: per query mean  Emb(calls,tok) Rer(calls,tok) LLM(calls,in,out) + decomposition']
    names = ['ablation:neither(native5)', 'HippoRAG2', 'ablation:DCS-only', 'ablation:EGR-only', 'BG-HippoRAG2', 'PropRAG', 'SDRAG', 'S2G-RAG']
    for ds in DS:
        out.append(f'% {ds}')
        for m in names:
            t = cost[ds][m]
            dec = t['per_question_mean']['external'].get('decomposition')
            ext = f"{dec['calls']:.2f}/{dec['input_tokens']:.0f}/{dec['output_tokens']:.0f}" if dec else '--'
            out.append(f"            {LABEL[m]} & " + ' & '.join(cost_cells(t, m)) + f' & {ext} \\\\')
    out += ['', '% prose numbers']
    for ds in DS:
        v = met[ds]
        out.append(f'## {ds} ctx: ' + ', '.join(f"{m}={x['final_qa_contexts_mean']:.2f}" for m, x in v['rows'].items()))
        for m, x in v['paired_bg_vs'].items():
            out.append(f"  BG vs {m}: dEM {x['delta_em']:+.1f} CI [{x['delta_em_ci'][0]:.1f},{x['delta_em_ci'][1]:.1f}]  "
                       f"dF1 {x['delta_f1']:+.1f} CI [{x['delta_f1_ci'][0]:.1f},{x['delta_f1_ci'][1]:.1f}]")
        s = v['bg_rerun_vs_sealed']
        out.append(f"  BG rerun vs sealed: same answer {s['same_normalized_answer']}/{s['n']} sealed EM {s['sealed_em']:.2f} F1 {s['sealed_f1']:.2f}")
    (d / 'tables.tex').write_text('\n'.join(out) + '\n')
    print('\n'.join(out))


if __name__ == '__main__':
    main()
