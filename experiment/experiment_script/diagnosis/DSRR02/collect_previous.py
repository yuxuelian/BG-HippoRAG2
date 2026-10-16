#!/usr/bin/env python3
"""Read DP02 completed metrics only; write under new experiment owner."""
import json
from pathlib import Path
import numpy as np
from scipy.stats import wilcoxon,binomtest
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def main():
    lines=['# 优化前DP02已完成阶段统计','', '只读取完整summary，不将success部分样本作为100题结果。旧实验rescue0/3都包含分解与逐步QA，没有严格组件off基线；该差异不能作为整个DSRR收益。新实验单次QA(off)才对应组件级比较。',
           '| 数据集 | n | rescue0 EM/F1 | 旧完整DSRR EM/F1 | ΔEM/F1 pp | 初始/最终FCR |','|---|---:|---:|---:|---:|---:|']
    out={}
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=ROOT/'experiment/experiment_results/diagnosis/DP02'/ds
        ns=[n for n in (1,10,100) if (folder/f'summary-{n}.json').exists()]
        if not ns:continue
        n=max(ns);s=load(folder/f'summary-{n}.json');a=s['arms']['rescue0'];b=s['arms']['rescue3'];assert s['completed']==n
        old=load(ROOT/'experiment/experiment_results/diagnosis/NR01-r2'/ds/f'summary-{n}.json')['arms']['rescue3']
        stats={}
        for metric in ('em','f1'):
            d=np.array([x[metric]-y[metric] for x,y in zip(b['per_item'],a['per_item'])]);rng=np.random.default_rng(42)
            boots=d[rng.integers(0,n,(10000,n))].mean(axis=1)*100;wins=int((d>1e-12).sum());losses=int((d< -1e-12).sum())
            p=binomtest(wins,wins+losses,.5).pvalue if metric=='em' and wins+losses else (float(wilcoxon(d).pvalue) if metric=='f1' and np.any(d) else 1.)
            stats[metric]={'delta_pp':float(d.mean()*100),'ci95_pp':np.quantile(boots,[.025,.975]).tolist(),'wins':wins,'losses':losses,'p_raw':p}
        fmt=lambda r:f'{100*r["em"]:.2f}/{100*r["f1"]:.2f}'
        lines.append(f'| {ds} | {n} | {fmt(a)} | {fmt(b)} | {s["delta_em_pp"]:+.2f}/{s["delta_f1_pp"]:+.2f} | {100*b["initial_fcr"]:.2f}/{100*b["fcr"]:.2f} |')
        lines+=['',f'{ds}：相对先前Qwen分解旧完整版本F1差{100*(b["f1"]-old["f1"]):+.3f}pp（planner和prompt混杂）；统计{stats}。','']
        out[ds]={'n':n,'path':str(folder/f'summary-{n}.json'),'summary':s,'paired_rescue_only':stats,'qwen_planner_previous_full':{k:v for k,v in old.items() if k!='per_item'},'planner_tokens':s.get('planner_usage'),'qwen_tokens':s['generation_usage']}
    (OWNER/'PREVIOUS_METRICS.md').write_text('\n'.join(lines)+'\n');(OWNER/'previous-metrics.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print({ds:d['n'] for ds,d in out.items()})
if __name__=='__main__':main()
