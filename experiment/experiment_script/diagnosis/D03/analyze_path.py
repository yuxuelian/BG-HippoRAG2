#!/usr/bin/env python3
"""Offline D03 intervention/abstention audit; no model calls."""
from pathlib import Path
import json,hashlib
from collections import Counter
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/D03':raise ValueError('Execute owned analysis')
    lines=['# D03槽位路径局部交换：smoke10审计','', '结论：三个数据集各10题完成，但零路径接受、零交换；不能将答案未下降解释为方法有效，也没有有效的在线局部交换检验。保持hold_no_intervention，不扩100，不改论文。',
        '', '| 数据集 | n | 原EM/F1% | D03 EM/F1% | ER/FCR% | 接受/交换 | proposal/verifier/QA调用 |','|---|---:|---:|---:|---:|---:|---:|']
    records={};calls=Counter();usage=Counter();reasons=Counter();examples=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;s=load(folder/'summary-10.json');fp=digest(load(folder/'contract.json'))
        ids=[r['id'] for r in s['iterative']['per_item']]
        canonical=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()]
        assert ids==canonical[:10] and len(set(ids))==10
        for i in ids:
            r=load(folder/'items'/f'{i}.json');assert r['status']=='success' and r['fingerprint']==fp
            assert r['keys']==r['original_keys'] and r['reused_from'] and not r['trace']['accepted']
            examples.append({'dataset':ds,'id':i,'question':r['question'],'reason':r['trace']['validation_reason'],'proposal':r['trace']['proposal']})
        assert s['baseline']['per_item']==s['iterative']['per_item']
        b=s['baseline'];c=s['iterative'];lines.append(f'| {ds} | 10 | {100*b["em"]:.2f}/{100*b["f1"]:.2f} | {100*c["em"]:.2f}/{100*c["f1"]:.2f} | {100*c["er"]:.2f}/{100*c["fcr"]:.2f} | {s["activated_queries"]}/{s["changed_order"]} | {s["calls"]["proposal"]}/{s["calls"]["verifier"]}/{s["calls"]["qa"]} |')
        records[ds]={'summary':str(folder/'summary-10.json'),'summary_sha256':hashlib.sha256((folder/'summary-10.json').read_bytes()).hexdigest(),'reasons':s['reason_counts'],'calls':s['calls'],'actual_usage':s['actual_usage'],'decision':s['decision']}
        calls.update(s['calls']);reasons.update(s['reason_counts'])
        for u in s['actual_usage'].values():usage.update(u)
        lines+=['',f'拒绝原因 {ds}：`{s["reason_counts"]}`。','']
    lines+=['','## 为什么没有激活','',
        '1. 结构协议仅允许subject→object正向连续链。现实问题经常先按描述识别对象，再反向查询关系；proposal输出了自然事实方向，而validator要求从anchor开始，方向未被显式建模。',
        '2. anchor要求逐字来自问题且等于首边subject，iPad4/iPad (4th generation)、描述性锚点/Eiffel 65等无法对齐。不是证明文本没有路径，而是当前表示与身份绑定不足。',
        '3. 比较问题需两条路径和比较算子，本版本明确不支持；模型仍常提出不连续边，被正确拒绝，不能为激活而接受。',
        '4. quote及实体匹配保守，goal_phrase有时不是问题原词，也被拒。没有任意降阈值绕过这些检查。',
        '5. MuSiQue 9/10由proposal直接abstain；无法仅凭模型拒绝证明证据不足。应先在训练/dev独立构造有可核验路径的合成/人工标注接线集，验证proposal对方向和别名的覆盖。',
        '', '## 实现核验','',
        '6项无模型单测通过：局部交换非路径原位、路径连续、无原文支持拒绝、abstain、verifier全检查；合成fixture证明交换函数可运行，不替代真实问题的在线激活。',
        '真实30题成功ID/contract指纹/原序不变/精确payload复用/指标向量一致通过；没有路径进入verifier，因此尚未验证在线语义核验和真实交换收益。未发现越界ID或silent reranker fallback，D03没有reranker。',
        '', '## 下一步边界','',
        '当前停止不是答案质量失败，而是机制覆盖失败。不能直接扩大样本宣称通过门禁，也不能据这30题gold改规则。下一候选需要先明确path traversal可反向、anchor描述绑定及别名支持证据，并在开发fixture验证后重新冻结、从canonical首题重测。比较问题应独立多分支设计，不混入单线性路径修复。',
        '', '## 实际成本','',f'调用：{dict(calls)}；token：{dict(usage)}；30条最终QA全部复用，0新增QA、0verifier、0rerank/SEF，0HTTP失败。成本是proposal开销，不是免费无损优化。']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n')
    (OWNER/'audit.json').write_text(json.dumps({'records':records,'calls':dict(calls),'actual_usage':dict(usage),'reasons':dict(reasons),'examples':examples,'selection':'hold_no_intervention'},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'calls':dict(calls),'usage':dict(usage),'reasons':dict(reasons)},indent=2))
if __name__=='__main__':main()
