#!/usr/bin/env python3
"""Offline D04-r1 latest completed stage audit, no inference."""
from pathlib import Path
from collections import Counter
import hashlib,json
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent

def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/D04-r1':raise ValueError('Owned copy only')
    lines=['# D04-r1逐槽位绑定验证','',
        '旧D04规划器30题全拒绝；r1明确query compiler不判断证据充分性，2个虚构问题online预检通过。7项离线单测通过。当前源冻结c4631fa，旧结果保留。',
        '固定DCF最终集合与原文，最终QA提示不变。只在所有slot字面grounding且独立语义verifier全部通过时，按slot支持顺序局部交换原位置。模型核验不等于人工保证。',
        '', '| 数据集 | n | 原EM/F1% | D04 EM/F1% | ΔEM/F1 pp | 接受/交换 | 决策 |','|---|---:|---:|---:|---:|---:|---|']
    records={};totalcalls=Counter();totalusage=Counter();changed=[];pending=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;stages=[]
        for n in (1,10,100):
            p=folder/f'summary-{n}.json'
            if p.exists():stages.append((n,load(p)))
        if not stages:pending.append(ds);continue
        n,s=stages[-1];fp=digest(load(folder/'contract.json'));c=s['iterative'];b=s['baseline']
        assert s['completed']==n and s['failed']==s['duplicates']==0
        ids=[r['id'] for r in c['per_item']];canonical=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()]
        assert ids==canonical[:n] and len(set(ids))==n and c['fcr']==b['fcr'] and c['er']==b['er']
        for i in ids:
            r=load(folder/'items'/f'{i}.json');assert r['status']=='success' and r['fingerprint']==fp and set(r['keys'])==set(r['original_keys']) and len(r['keys'])==len(set(r['keys']))
            trace=r['trace'];path=set(trace['path']) if trace['accepted'] else set()
            assert all(r['keys'][j]==k for j,k in enumerate(r['original_keys']) if k not in path)
            for binding in trace['bindings']:
                if binding['abstain']:continue
                # These checks apply to accepted paths; rejected binding remains diagnostic.
                if trace['accepted']:
                    assert all(u in trace['units'] for u in binding['unit_ids'])
            if not trace['changed']:assert r['reused_from']
        records[ds]={'n':n,'summary':str(folder/f'summary-{n}.json'),'decision':s['decision'],'reasons':s['reason_counts'],'calls':s['calls'],'usage':s['actual_usage'],'accepted':s['activated_queries'],'changed':s['changed_order']}
        lines.append(f'| {ds} | {n} | {100*b["em"]:.2f}/{100*b["f1"]:.2f} | {100*c["em"]:.2f}/{100*c["f1"]:.2f} | {s["delta_em_pp"]:+.2f}/{s["delta_f1_pp"]:+.2f} | {s["activated_queries"]}/{s["changed_order"]} | {s["decision"]} |')
        totalcalls.update(s['calls'])
        for u in s['actual_usage'].values():totalusage.update(u)
        for r in load(folder/f'paired-audit-{n}.json'):
            if r['before']['answer']!=r['after']['answer'] or r['delta_f1']!=0:
                changed.append({'dataset':ds,**r})
    lines+=['','## 拒绝与开销']
    for ds,r in records.items():lines+=['',f'{ds} n={r["n"]}: {r["reasons"]}；calls={r["calls"]}。']
    lines+=['',f'已完成阶段合计调用{dict(totalcalls)}；token{dict(totalusage)}。仅已完成summary统计，不将正在进行部分当已完成。最终QA精确复用不计新调用，不等于线上部署免费。',
        '', '## 答案变化']
    for r in changed:
        lines+=['',f'### {r["dataset"]} `{r["id"]}`',r['question'],f'- {r["before"]["answer"]} → {r["after"]["answer"]}；ΔF1={r["delta_f1"]:+.3f}。',
            f'- slot plan={r["trace"]["proposal"]}。',f'- bindings={r["trace"]["bindings"]}。']
    lines+=['','## 结论边界','',
        '实际交换才算干预；接受但原序已满足不算质量增益。若指标没有变化，不能称有效；零交换hold，不扩100；10题退化停并审计；通过集自动100。任何100结果仍需full授权，不继承旧D01/D02授权。',
        '题目与原文已在前轮探索中暴露，这不是独立未见测试。没有修改gold/最终答案解析来制造收益。状态保持hold，不更新论文。']
    if pending:lines+=['',f'尚无完成summary：{pending}']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n')
    (OWNER/'audit.json').write_text(json.dumps({'records':records,'calls':dict(totalcalls),'tokens':dict(totalusage),'changed':changed,'pending':pending,'selection':'hold'},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'records':records,'calls':dict(totalcalls),'tokens':dict(totalusage)},indent=2))
if __name__=='__main__':main()
