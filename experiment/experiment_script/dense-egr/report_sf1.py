"""Print the manuscript main-table SF1 values from the SF1 baseline results.

Reads only existing artifacts; no model calls.
"""
import argparse, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'experiment/experiment_results/sf1-baselines'
BASELINES = ('HippoRAG', 'CatRAG', 'PropRAG')
LABEL = {'HippoRAG': 'HippoRAG2', 'CatRAG': 'CatRAG', 'PropRAG': 'PropRAG'}
DATASETS = ('hotpotqa', 'two_wiki', 'musique')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    rows = []
    for baseline in BASELINES:
        row = {'baseline': baseline, 'label': LABEL[baseline]}
        for dataset in DATASETS:
            p = OUT / baseline / dataset / 'summary.json'
            if not p.exists():
                row[dataset] = None
                continue
            s = json.loads(p.read_text())
            assert s['n'] == 1000, f'{baseline}/{dataset} incomplete: n={s["n"]}'
            row[dataset] = {'sf1_pct': s['sf1_pct'], 'em': s['em'],
                            'em0_semantic_mean': s['em0_semantic_mean'],
                            'gold_conflict_n': s['gold_conflict_n'],
                            'judge_failed_n': s['judge_failed_n'],
                            'judge_mode_fallback_n': s['thinking_disabled_fallbacks'],
                            'sf1_excluding_gold_conflicts_pct': s['sf1_excluding_gold_conflicts_pct']}
        rows.append(row)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    print('| 方法 | HotpotQA SF1 | 2Wiki SF1 | MuSiQue SF1 |')
    print('|---|---|---|---|')
    for row in rows:
        cells = []
        for dataset in DATASETS:
            v = row[dataset]
            cells.append('--' if v is None else f"{v['sf1_pct']:.1f}")
        print(f"| {row['label']} | " + ' | '.join(cells) + ' |')
    print()
    print('| 方法 | 数据集 | EM(%) | SF1(%) | EM=0 均分 | gold冲突 | 判定失败 | 兜底判定 |')
    print('|---|---|---|---|---|---|---|---|')
    for row in rows:
        for dataset in DATASETS:
            v = row[dataset]
            if v is None:
                continue
            print(f"| {row['label']} | {dataset} | {v['em']*100:.1f} | {v['sf1_pct']:.1f} | "
                  f"{v['em0_semantic_mean']:.3f} | {v['gold_conflict_n']} | {v['judge_failed_n']} | "
                  f"{v['judge_mode_fallback_n']} |")


if __name__ == '__main__':
    main()
