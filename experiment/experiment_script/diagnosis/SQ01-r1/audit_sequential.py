#!/usr/bin/env python3
"""Offline sequential QA audit; no new LLM calls or gold-based answer edits."""
from pathlib import Path
from collections import Counter
import json,hashlib
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/SQ01-r1':raise ValueError('Owned analysis only')
    lines=['# 独立逐步问答SQ01-r1验证','',
        '每步：原始全部context＋此前全部结构化问答＋当前子问题；最后一步是原问题。无检索/排序/压缩改动。原DCF reference精确核验并复用；步骤无充分支持时复用原答案，回退不计逐步求解完成。',
        '原SQ01协议允许长句导致评分损失；r1提示明确仅最小目标值，未从长答案抽取gold或修改评价。该协议变化重新冻结并从首题重启。',
        '', '| 数据集 | n | 原EM/F1% | 逐步EM/F1% | ΔEM/F1 pp | 完成/回退 | plan/step新调用 | 门禁 |','|---|---:|---:|---:|---:|---:|---:|---|']
    records={};calls=Counter();usage=Counter();examples=[];pending=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;stages=[n for n in (1,10,100) if (folder/f'summary-{n}.json').exists()]
        if not stages:pending.append(ds);continue
        n=max(stages);s=load(folder/f'summary-{n}.json');fp=digest(load(folder/'contract.json'))
        ids=[r['id'] for r in s['sequential']['per_item']];canonical=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()]
        assert ids==canonical[:n] and s['completed']==n and s['failed']==s['duplicates']==0
        for i in ids:
            r=load(folder/'items'/f'{i}.json');assert r['status']=='success' and r['fingerprint']==fp and r['query_id']==i
            assert r['questions'][-1]==r['question'] if r['questions'] else r['fallback']
            for j,body in enumerate(r['step_responses']):
                req=load(folder/'step-requests'/i/f'{j}.json');data=json.loads(req['payload']['messages'][1]['content'])
                assert data['current_question']==r['questions'][j]
                assert [p['passage_id'] for p in data['context_all']]==r['keys']
                assert data['completed_qa']==r['history'][:j]
        b=s['baseline'];c=s['sequential'];assert c['er']==b['er'] and c['fcr']==b['fcr'] and c['coverage_at_5']==b['coverage_at_5']
        lines.append(f'| {ds} | {n} | {100*b["em"]:.2f}/{100*b["f1"]:.2f} | {100*c["em"]:.2f}/{100*c["f1"]:.2f} | {s["delta_em_pp"]:+.2f}/{s["delta_f1_pp"]:+.2f} | {s["completed_sequential"]}/{s["fallback_count"]} | {s["calls"]["plan"]}/{s["calls"]["step"]} | {s["decision"]} |')
        records[ds]={'n':n,'summary':str(folder/f'summary-{n}.json'),'summary_sha256':hashlib.sha256((folder/f'summary-{n}.json').read_bytes()).hexdigest(),'decision':s['decision'],'reasons':s['reason_counts'],'calls':s['calls'],'usage':s['actual_usage'],'mean_steps':s['avg_steps_attempted'],'context_k':s['avg_k']}
        calls.update(s['calls'])
        for u in s['actual_usage'].values():usage.update(u)
        for row in load(folder/f'paired-audit-{n}.json'):
            examples.append({'dataset':ds,**row})
    lines+=['','## 调用与回退']
    for ds,s in records.items():lines+=['',f'{ds} n={s["n"]}：{s["reasons"]}，平均尝试步骤{s["mean_steps"]:.2f}。']
    lines+=['',f'已完成阶段实际新调用{dict(calls)}，tokens={dict(usage)}。每次step均重复完整上下文；缓存或回退基线不是部署免费调用。没有外部API调用。',
        '', '## 变化/回退逐题检查']
    for r in examples:
        if r['delta_f1']==0 and r['reason']=='completed':continue
        lines+=['',f'### {r["dataset"]} `{r["id"]}`',r['question'],f'- {r["answer_before"]} → {r["answer_after"]}，ΔF1={r["delta_f1"]:+.4f}，{r["reason"]}。',f'- 问答历史：{r["history"]}。']
    lines+=['','## 边界与决策','',
        'history是模型生成，不是gold；引用ID有效不等于关系蕴含正确。分解可能过早绑定错误实体，后续可能纠正也可能传播；现有资料无子问题人工gold，不自动把所有中间结果当正确。',
        '步骤完成比例与答案正确率分开；fallback题保持原答案不证明逐步策略有效。质量门禁通过不是显著收益。没有改变原证据顺序/集合或答案侧gold别名，当前selection hold，不更新论文。全量需新授权。']
    if pending:lines+=['',f'尚未完成summary：{pending}']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n');(OWNER/'audit.json').write_text(json.dumps({'records':records,'calls':dict(calls),'tokens':dict(usage),'examples':examples,'selection':'hold'},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'records':records,'calls':dict(calls),'tokens':dict(usage)},indent=2))
if __name__=='__main__':main()
