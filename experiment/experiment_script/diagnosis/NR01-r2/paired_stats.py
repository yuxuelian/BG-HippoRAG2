#!/usr/bin/env python3
"""Offline final gate stats and effect decomposition, no new model calls."""
from pathlib import Path
import json
import numpy as np
from scipy.stats import binomtest,wilcoxon
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def main():
    if OWNER.name!='NR01-r2':raise ValueError('Owned analysis')
    out={}
    for ds in ('hotpotqa','two_wiki','musique'):
        s=load(OWNER/ds/'summary-100.json');a=s['arms']['rescue3']['per_item'];b=s['arms']['rescue0']['per_item'];assert [r['id'] for r in a]==[r['id'] for r in b]
        tests={}
        for m in ('em','f1','fcr','er'):
            d=np.array([x[m]-y[m] for x,y in zip(a,b)]);rng=np.random.default_rng(42);boots=d[rng.integers(0,100,(10000,100))].mean(axis=1)*100
            w=int((d>1e-12).sum());l=int((d< -1e-12).sum())
            if m in ('em','fcr'):p=binomtest(w,w+l,.5).pvalue if w+l else 1.
            else:p=float(wilcoxon(d).pvalue) if np.any(d) else 1.
            tests[m]={'delta_pp':float(d.mean()*100),'ci95_pp':np.quantile(boots,[.025,.975]).tolist(),'wins':w,'losses':l,'ties':100-w-l,'p_raw':p}
        groups={}
        for name,idx in [('new_complete_chain',[j for j,(x,y) in enumerate(zip(a,b)) if x['fcr'] and not y['fcr']]),('already_complete',[j for j,(x,y) in enumerate(zip(a,b)) if x['fcr'] and y['fcr']]),('still_incomplete',[j for j,x in enumerate(a) if not x['fcr']])]:
            groups[name]={'n':len(idx),'delta_em_count':sum(a[j]['em']-b[j]['em'] for j in idx),'total_f1_contribution_pp':sum(a[j]['f1']-b[j]['f1'] for j in idx)}
        out[ds]={'tests':tests,'groups':groups,'arms':{k:{m:v for m,v in arm.items() if m!='per_item'} for k,arm in s['arms'].items()}}
    for m in ('em','f1','fcr','er'):
        family=sorted([r['tests'][m] for r in out.values()],key=lambda x:x['p_raw']);prev=0
        for j,x in enumerate(family):prev=max(prev,min(1,x['p_raw']*(3-j)));x['p_holm3']=prev
    lines=['# NR01-r2 100题配对统计','', '补检索3轮减补检索0轮；同初始Native15＋Dense5、Native-only SEF。10000次配对bootstrap/seed42；EM/FCR exact McNemar/binomial，F1/ER双侧Wilcoxon；每指标跨三集Holm。探索性分析，不显著不代表等效。',
        '', '| 数据集 | ΔEM pp | EM CI | ΔF1 pp | F1 CI | F1 raw/Holm p | ΔFCR pp |','|---|---:|---|---:|---|---|---:|']
    for ds,r in out.items():
        e=r['tests']['em'];f=r['tests']['f1'];lines.append(f'| {ds} | {e["delta_pp"]:+.2f} | {e["ci95_pp"]} | {f["delta_pp"]:+.2f} | {f["ci95_pp"]} | {f["p_raw"]:.4f}/{f["p_holm3"]:.4f} | {r["tests"]["fcr"]["delta_pp"]:+.2f} |')
        lines+=['',f'{ds}：{r["groups"]}。']
    lines+=['','只有100题，不能据此晋升或更新论文；同payload复用/历史模型数值波动及当前生成协议仍限制解释。全量需当前用户明确授权。']
    (OWNER/'paired-statistics.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');(OWNER/'PAIRED_STATISTICS.md').write_text('\n'.join(lines)+'\n');print(json.dumps(out,indent=2))
if __name__=='__main__':main()
