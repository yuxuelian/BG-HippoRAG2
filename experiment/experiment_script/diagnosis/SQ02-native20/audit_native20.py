#!/usr/bin/env python3
"""Offline Native20 sequential QA and matched-prefix context-source audit."""
from pathlib import Path
from collections import Counter
import hashlib,json
import numpy as np
from scipy.stats import binomtest,wilcoxon
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def paired(a,b):
    assert [x['id'] for x in a]==[x['id'] for x in b]
    result={}
    for m in ('em','f1'):
        d=np.array([x[m]-y[m] for x,y in zip(a,b)]);n=len(d);rng=np.random.default_rng(42);boots=d[rng.integers(0,n,(10000,n))].mean(axis=1)*100
        w=int((d>1e-12).sum());l=int((d< -1e-12).sum());p=binomtest(w,w+l,.5).pvalue if m=='em' and w+l else (float(wilcoxon(d).pvalue) if m=='f1' and np.any(d) else 1.)
        result[m]={'delta_pp':float(d.mean()*100),'ci95_pp':np.quantile(boots,[.025,.975]).tolist(),'wins':w,'losses':l,'ties':n-w-l,'p_raw':p}
    return result

def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/SQ02-native20':raise ValueError('Use owned analysis')
    lines=['# SQ02 Native Top20逐步问答实验','',
        'Native/PPR Top20原文原序，无DCD、Dense重排或SEF。唯一变化为生成context来源，plan/step提示及服务保持SQ01-r1；同问题plan精确payload复用，旧step不复用。Native单次QA独立基线，不与DCF基线混用。',
        '', '| 数据集 | n | Native20单次 EM/F1% | Native20逐步 EM/F1% | ΔEM/F1 pp | 完成/回退 | 旧DCF逐步（同prefix）EM/F1% | 决策 |','|---|---:|---:|---:|---:|---:|---:|---|']
    records={};calls=Counter();usage=Counter();cases=[];cross=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;stages=[n for n in (1,10,100) if (folder/f'summary-{n}.json').exists()]
        if not stages:continue
        n=max(stages);s=load(folder/f'summary-{n}.json');fp=digest(load(folder/'contract.json'));a=s['sequential']['per_item'];b=s['baseline']['per_item']
        ids=[r['id'] for r in a];canonical=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()]
        assert ids==canonical[:n] and s['completed']==n and s['failed']==s['duplicates']==0
        oldroot=ROOT/'experiment/experiment_results/diagnosis/SQ01-r1'/ds;oldsum=load(oldroot/f'summary-{n}.json');old=oldsum['sequential']['per_item'];assert ids==[r['id'] for r in old]
        assert a[0].keys()==b[0].keys()
        flips=Counter()
        for i in ids:
            r=load(folder/'items'/f'{i}.json');o=load(oldroot/'items'/f'{i}.json')
            assert r['status']=='success' and r['fingerprint']==fp and len(r['keys'])==len(set(r['keys']))==20
            assert r['plan']==o['plan'] and r['reused_plan_from']
            flips[f'{int(o["completed_sequential"])}->{int(r["completed_sequential"])}']+=1
            for j,_ in enumerate(r['step_responses']):
                req=load(folder/'step-requests'/i/f'{j}.json');d=json.loads(req['payload']['messages'][1]['content'])
                assert [p['passage_id'] for p in d['context_all']]==r['keys'] and d['completed_qa']==r['history'][:j]
            if r['completed_sequential']!=o['completed_sequential'] or r['answer']!=o['answer']:
                cross.append({'dataset':ds,'id':i,'question':r['question'],'native_answer':r['answer'],'dcf_answer':o['answer'],'native_reason':r['reason'],'dcf_reason':o['reason'],'native_history':r['history'],'dcf_history':o['history']})
        assert s['baseline']['er']==s['sequential']['er'] and s['baseline']['fcr']==s['sequential']['fcr']
        comparisons={'vs_native_single':paired(a,b),'vs_dcf_sequential':paired(a,old)}
        c=s['sequential'];bs=s['baseline'];os=oldsum['sequential']
        lines.append(f'| {ds} | {n} | {100*bs["em"]:.2f}/{100*bs["f1"]:.2f} | {100*c["em"]:.2f}/{100*c["f1"]:.2f} | {s["delta_em_pp"]:+.2f}/{s["delta_f1_pp"]:+.2f} | {s["completed_sequential"]}/{s["fallback_count"]} | {100*os["em"]:.2f}/{100*os["f1"]:.2f} | {s["decision"]} |')
        records[ds]={'n':n,'summary':str(folder/f'summary-{n}.json'),'decision':s['decision'],'completion_flip_dcf_to_native':dict(flips),'reasons':s['reason_counts'],'calls':s['calls'],'usage':s['actual_usage'],'comparisons':comparisons,'reused_plans':s['reused_question_plans']}
        calls.update(s['calls'])
        for u in s['actual_usage'].values():usage.update(u)
        cases.extend({'dataset':ds,**r} for r in load(folder/f'paired-audit-{n}.json'))
    # Exploratory family: three datasets per comparison and metric; stage sizes noted, not pooled.
    for pair in ('vs_native_single','vs_dcf_sequential'):
        for metric in ('em','f1'):
            family=sorted([r['comparisons'][pair][metric] for r in records.values()],key=lambda x:x['p_raw']);prev=0
            for j,t in enumerate(family):prev=max(prev,min(1,t['p_raw']*(len(family)-j)));t['p_holm']=prev
    lines+=['','## 成本与跨context完成状态','',f'已完成prefix合计新调用{dict(calls)}，tokens {dict(usage)}；plan复用不重复调用，但生产部署需计plan成本。全部步骤都重复20段上下文，不把实验缓存当线上免费。']
    for ds,r in records.items():
        lines+=['',f'### {ds}',f'- DCF逐步完成→Native逐步完成：{r["completion_flip_dcf_to_native"]}；回退原因{r["reasons"]}。',
            '- 配对统计（10000次bootstrap seed42；EM exact McNemar/binomial；F1 Wilcoxon；每比较/指标跨集Holm；探索性，不显著不等于等效）：','```json',json.dumps(r['comparisons'],indent=2),'```']
    lines+=['','## 逐题答案变化（对Native单次）']
    for r in cases:
        if r['delta_f1']==0 and r['metrics_after']['em']==r['metrics_before']['em']:continue
        lines+=['',f'### {r["dataset"]} `{r["id"]}`',r['question'],f'- {r["answer_before"]} → {r["answer_after"]}；ΔF1={r["delta_f1"]:+.3f}；{r["reason"]}。',f'- history={r["history"]}。']
    lines+=['','## 结论边界','',
        '相对Native20单次才检验逐步生成收益；相对DCF逐步改变的是候选来源+过滤+数量+内容，不可只归因SEF误删。相同plan降低分解差异，但历史模型输出/后端波动仍存在。fallback意味着未完成逐步推理，原答案保留不代表机制有效。Gold只离线评价，未用来选择步骤或修答案。',
        '本次试验门禁通过仅表示未触发退化阈值，不是显著提升；full尚未授权。当前不更新论文或自动晋升。']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n');(OWNER/'audit.json').write_text(json.dumps({'records':records,'calls':dict(calls),'tokens':dict(usage),'changed_vs_native':cases,'changed_vs_dcf':cross},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'records':records,'calls':dict(calls),'tokens':dict(usage)},indent=2))
if __name__=='__main__':main()
