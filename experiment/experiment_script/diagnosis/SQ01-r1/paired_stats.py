#!/usr/bin/env python3
"""Offline paired uncertainty, fallback and completed-only diagnostics."""
import json
from pathlib import Path
import numpy as np
from scipy.stats import binomtest,wilcoxon
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
def load(p):return json.loads(p.read_text())
def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/SQ01-r1':raise ValueError('Owned analysis')
    out={};lines=['# SQ01-r1配对统计（探索性100题）','', '10000次paired bootstrap seed42；EM exact McNemar/binomial，F1双侧Wilcoxon；每指标跨三集Holm校正。固定预测，零模型调用；CI仅反映问题抽样不确定性，不包括模型/服务重复波动。',
      '', '| 数据集 | ΔEM pp | EM 95%CI | ΔF1 pp | F1 95%CI | F1 Holm p |','|---|---:|---|---:|---|---:|']
    for ds in ('hotpotqa','two_wiki','musique'):
        s=load(OWNER/ds/'summary-100.json');a=s['sequential']['per_item'];b=s['baseline']['per_item'];assert [r['id'] for r in a]==[r['id'] for r in b]
        metrics={}
        for m in ('em','f1'):
            d=np.array([x[m]-y[m] for x,y in zip(a,b)]);rng=np.random.default_rng(42);boots=d[rng.integers(0,100,(10000,100))].mean(axis=1)*100
            w=int((d>1e-12).sum());l=int((d< -1e-12).sum())
            p=binomtest(w,w+l,.5).pvalue if m=='em' and w+l else (float(wilcoxon(d).pvalue) if m=='f1' and np.any(d) else 1.)
            metrics[m]={'delta_pp':float(d.mean()*100),'ci95_pp':np.quantile(boots,[.025,.975]).tolist(),'wins':w,'losses':l,'ties':100-w-l,'p_raw':p}
        successful={r['query_id'] for p in (OWNER/ds/'items').glob('*.json') if (r:=load(p))['completed_sequential']}
        groups={}
        for name,subset in [('completed',successful),('fallback',set(r['id'] for r in a)-successful),('full_chain',{r['id'] for r in a if r['fcr']})]:
            aa=[r for r in a if r['id'] in subset];bb=[r for r in b if r['id'] in subset];n=len(aa)
            groups[name]={'n':n,'em':sum(r['em'] for r in aa)/n if n else None,'f1':sum(r['f1'] for r in aa)/n if n else None,'delta_f1_pp':100*sum(x['f1']-y['f1'] for x,y in zip(aa,bb))/n if n else None}
        out[ds]={'metrics':metrics,'groups':groups}
    for m in ('em','f1'):
        fam=sorted([d['metrics'][m] for d in out.values()],key=lambda x:x['p_raw']);last=0
        for j,x in enumerate(fam):last=max(last,min(1,x['p_raw']*(3-j)));x['p_holm3']=last
    for ds,d in out.items():
        e=d['metrics']['em'];f=d['metrics']['f1'];lines.append(f'| {ds} | {e["delta_pp"]:+.3f} | {e["ci95_pp"]} | {f["delta_pp"]:+.3f} | {f["ci95_pp"]} | {f["p_holm3"]:.4g} |')
        lines+=['',f'{ds}：{d["groups"]}。','']
    lines+=['','完成子集是模型自选择，不与全体直接比较作因果结论；fallback没有新答案，不能作为逐步方法成功。未达到显著性不代表等效。全量尚未授权。']
    (OWNER/'paired-statistics.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');(OWNER/'PAIRED_STATISTICS.md').write_text('\n'.join(lines)+'\n');print(json.dumps(out,indent=2))
if __name__=='__main__':main()
