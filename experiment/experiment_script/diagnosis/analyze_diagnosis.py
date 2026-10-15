#!/usr/bin/env python3
"""Offline-only reconciliation/report; never performs inference or runtime selection."""
import json
from pathlib import Path
import hashlib

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=ROOT/'experiment/experiment_results/diagnosis/D01'

def load(p):return json.loads(p.read_text())
def main():
    if OWNER not in Path(__file__).resolve().parents:raise ValueError('Use owned analysis copy')
    lines=['# D01诊断结果与门禁审计','',
        '固定候选QA重放，非新检索。全部条件固定Qwen3.5-9B-AWQ-4bit、temp0/max2000、thinkingfalse；reference来自精确payload核验的冻结成功结果。历史参考与当前生成服务仍可能有后端数值波动，不能声称严格因果。',
        '', '等预算指逐题段落数相同，不是token相同；实体连接仅标题词重叠贪心排序，不是完整实体消歧。',
        '', '## 各阶段结果','', '| 数据集 | n | 条件 | EM% | F1% | ΔF1 pp | ER% | FCR% | K | QA输入tokens | 门禁 |','|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|']
    detail={};resources={};missing=[];counts=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        d=OWNER/ds;detail[ds]={};gold={}
        for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines():
            r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
        for n in (1,10,100,1000):
            p=d/f'summary-{n}.json'
            if not p.exists():missing.append(str(p));continue
            s=load(p);assert s['requested']==s['completed']==n and s['failed']==s['duplicates']==0
            counts.append({'dataset':ds,'stage':n,'workers':s['configured_workers'],'peak':s['peak_concurrent_query_workers'],'inactive':s['inactive_arms']})
            for arm,a in s['arms'].items():
                assert len(a['per_item'])==len({r['id'] for r in a['per_item']})==n
                assert abs(sum(r['f1'] for r in a['per_item'])/n-a['f1'])<1e-10
                lines.append(f'| {ds} | {n} | {arm} | {100*a["em"]:.2f} | {100*a["f1"]:.2f} | {a["delta_f1_pp"]:+.2f} | {100*a["evidence_recall"]:.2f} | {100*a["fcr"]:.2f} | {a["avg_k"]:.2f} | {a["avg_final_prompt_tokens"]:.1f} | {a["gate_decision"]} |')
            audit=load(d/f'paired-audit-{n}.json');regress=[]
            for r in audit:
                if r['delta_f1']>=-1e-12 and r['metrics_after']['em']>=r['metrics_before']['em']:continue
                i=r['id'];g=gold[i];old=r['keys_before'];new=r['keys_after']
                item=load(d/r['arm']/'items'/f'{i}.json')
                ref=load(d/'dcf/items'/f'{i}.json')
                assert int(g<=set(new))==r['metrics_after']['fcr']
                same=set(old)==set(new)
                if same:category='same_set_order_change; answer/format sensitivity or backend variation, not evidence loss'
                elif (g&set(old))-set(new):category='selected_gold_removed; check bridge/evidence loss and answer change'
                else:category='set_changed_without_losing_hit_gold; distractor/format/backend effects unresolved'
                regress.append({**r,'removed_gold':list((g&set(old))-set(new)),'cause_classification':category,
                    'titles_before':[t.split('\n',1)[0] for t in r['context_before']], 'titles_after':[t.split('\n',1)[0] for t in r['context_after']],
                    'gold_positions_before':[j+1 for j,k in enumerate(old) if k in g],'gold_positions_after':[j+1 for j,k in enumerate(new) if k in g],
                    'protocol_before':ref['answer_protocol'],'protocol_after':item['answer_protocol']})
            detail[ds][str(n)]=regress
        calls=[]
        for p in d.glob('*/*/*.json'):
            if p.parent.name not in ('requests','recovery-requests'):continue
            r=load(p);assert r['status']=='responded' and r['http_status']==200
            body=json.loads(r['raw']);calls.append(body['usage'])
        rr=list((d/'rerank-pool').glob('*.json'))+list((d/'rerank-selected').glob('*.json'))
        for p in rr:assert load(p)['http_status']==200
        resources[ds]={'qa_requests':len(calls),'rerank_requests':len(rr),'actual_qa_usage':{k:sum(c.get(k,0) for c in calls) for k in ('prompt_tokens','completion_tokens','total_tokens')},'new_sef_calls':0,'index_instances':0}
    lines+=['','## 当前最大共同阶段的核心对照解读']
    for ds in ('hotpotqa','two_wiki','musique'):
        p=OWNER/ds/'summary-1000.json'
        if not p.exists():p=OWNER/ds/'summary-100.json'
        if not p.exists():continue
        s=load(p);base=s['arms']['dcf'];baseby={r['id']:r for r in base['per_item']}
        lines+=['',f'### {ds} n={s["completed"]}']
        for arm,a in s['arms'].items():
            if arm=='dcf':continue
            up=sum(r['em']>baseby[r['id']]['em'] for r in a['per_item'])
            down=sum(r['em']<baseby[r['id']]['em'] for r in a['per_item'])
            chain_gain=sum(r['fcr']>baseby[r['id']]['fcr'] for r in a['per_item'])
            chain_loss=sum(r['fcr']<baseby[r['id']]['fcr'] for r in a['per_item'])
            save=100*(1-a['avg_final_prompt_tokens']/base['avg_final_prompt_tokens'])
            lines.append(f'- {arm}：ΔEM={a["delta_em_pp"]:+.2f}pp，ΔF1={a["delta_f1_pp"]:+.2f}pp；EM错→对{up}题、对→错{down}题；完整链新增{chain_gain}题、丢失{chain_loss}题；QA输入token减少{save:+.1f}%。{a["gate_decision"]}，不代表统计显著或等效。')
    lines+=['','## 资源与协议','', '以下是本实验实际新QA请求，包含格式恢复；缓存参考及跨条件复用不计新调用。', '', '```json',json.dumps(resources,ensure_ascii=False,indent=2),'```',
        '', '## 退化逐题审计','', '完整输入段落、前后ID/顺序、答案、EM/F1与Recall1/2/5、coverage/full5均保存在paired-audit-N.json；本目录regression-audit.json进一步列出gold丢失、标题顺序与错误分类。']
    for ds,stages in detail.items():
        lines+=['',f'### {ds} smoke10退化']
        for r in stages.get('10',[]):
            lines.append(f'- `{r["arm"]}` / `{r["id"]}`：`{r["answer_before"]}` → `{r["answer_after"]}`；ΔF1={r["delta_f1"]:+.3f}；FCR {r["metrics_before"]["fcr"]}→{r["metrics_after"]["fcr"]}；{r["cause_classification"]}。')
    lines+=['','## 审计意见','',
        '此前smoke10退化条件保持hold；用户随后明确授权全部条件（含退化）全量描述性比较，human_authorized_gate_skip仅豁免剩余大小/质量门禁，不更改已失败/held的历史状态。每条件仍用canonical同一前缀，没有换题、调阈值、改模型或按gold修复排序。',
        '同集合排序若FCR不变而答案变化，说明证据在场不能保证答案正确；不等于证明是某一种注意力/推理内部机制。',
        '当前全部条件selection=hold_diagnostic_only，不改论文；全量也不自动晋升候选或宣称显著有效。完整矩阵可用于报告负结果及后续独立验证设计。']
    if missing:lines+=['','尚未完成的阶段：']+[f'- `{p}`' for p in missing]
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n')
    (OWNER/'regression-audit.json').write_text(json.dumps(detail,ensure_ascii=False,indent=2)+'\n')
    (OWNER/'reconciliation.json').write_text(json.dumps({'missing_stages':missing,'resources':resources,'stages':counts},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'missing':missing,'resources':resources},indent=2))

if __name__=='__main__':main()
