#!/usr/bin/env python3
"""Offline D02 gate diagnosis, no calls and no change to candidate policy."""
from pathlib import Path
import json

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent

def load(p):return json.loads(p.read_text())
def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/D02-r1':raise ValueError('Execute owned analysis')
    lines=['# D02-r1 问题条件化迭代排序验证','',
        '参考DCF最终集合固定，原文/数量/最终QA提示不变；新增关系抽取只用于排序，不插入QA。Gold仅在生成后评分。历史参考/同payload复用仍可能存在后端波动混杂，不称严格因果。',
        '', '初版369eb8c首题因关系标签逐字校验和仅标题连接未激活，保留D02；r1修复并冻结d97e41f，同一首题重启。关系引文与实体逐字校验不等于验证语义蕴含；frontier最多3实体不是完整beam search。',
        '', '| 数据集 | n | DCF EM/F1 | 静态重排F1 | 迭代EM/F1 | ΔF1 pp | FCR | 激活题数 | 与静态顺序不同 | 判定 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---|']
    resources={};audits=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;resources[ds]={}
        for n in (1,10,100):
            p=folder/f'summary-{n}.json'
            if not p.exists():continue
            s=load(p);assert s['requested']==s['completed']==n and s['failed']==s['duplicates']==0
            c=s['iterative'];b=s['baseline'];st=s['static_rerank_comparator'];diff=0;ordered=[]
            assert c['er']==b['er'] and c['fcr']==b['fcr']
            for r in c['per_item']:
                i=r['id'];row=load(folder/'items'/f'{i}.json');assert len(row['keys'])==len(row['original_keys']) and set(row['keys'])==set(row['original_keys'])
                static=row['trace'][0]['static'];diff+=row['keys']!=static;ordered.append(row)
            lines.append(f'| {ds} | {n} | {100*b["em"]:.2f}/{100*b["f1"]:.2f} | {100*st["f1"] if st else float("nan"):.2f} | {100*c["em"]:.2f}/{100*c["f1"]:.2f} | {s["delta_f1_pp"]:+.2f} | {100*c["fcr"]:.2f} | {s["activated_queries"]}/{n} | {diff}/{n} | {s["decision"]} |')
            actual=sum(s['calls'][k] for k in ('extract','qa','recovery'))
            resources[ds][str(n)]={'calls':s['calls'],'usage':s['actual_usage'],'reuse':s['reused_qa_items'],'avg_k':s['avg_k'],'avg_context_characters':s['avg_context_characters'],'avg_qa_prompt_tokens':s['avg_final_prompt_tokens'],'wall_seconds':s['wall_seconds'],'concurrency':s['peak_query_concurrency']}
            if n==1:continue
            per=load(folder/f'paired-audit-{n}.json')
            for r in per:
                if r['delta_f1']>=0 and r['after']['metrics']['em']>=r['before']['metrics']['em']:continue
                static=next(x['trace'][0]['static'] for x in ordered if x['query_id']==r['id'])
                equal_static=r['after']['keys']==static
                audit={**r,'classification':'same-set ordering/answer binding or format sensitivity; no missing evidence; no gold-based repair', 'same_order_as_static':equal_static}
                audits.append(audit)
                lines+=['',f'### {ds} n={n} `{r["id"]}`',f'- 问题：{r["question"]}',f'- 答案：{r["before"]["answer"]} → {r["after"]["answer"]}，ΔF1={r["delta_f1"]:+.3f}。',
                    f'- FCR：{r["before"]["metrics"]["fcr"]}→{r["after"]["metrics"]["fcr"]}；迭代顺序等于静态重排：{equal_static}。',
                    '- 全段落/ID/排序/Recall1,2,5/coverage5/full5和桥接引文见paired-audit及regression-audit.json；不能把格式差异全部归因推理失败。']
    lines+=['','## 资源','', '抽取开销单列，不把新增调用隐藏成“无成本排序”。QA复用要求精确payload一致。','```json',json.dumps(resources,ensure_ascii=False,indent=2),'```',
        '', '## 决策','', '当前selection=hold；不晋升champion，不修改论文。Hotpot/2Wiki在10题质量门禁退化而停止100扩展；MuSiQue通过10题后100。旧D01的full授权不适用于D02。',
        '机制限制：抽取最多8条可能遗漏关键关系；实体需在引文中逐字出现，代词/别名会被拒；literal quote不能证明实体角色绑定正确；静态与条件融合可能保持相同顺序。以上不根据测试gold直接修正，后续如修改必须新候选并同prefix重测。']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n')
    (OWNER/'regression-audit.json').write_text(json.dumps(audits,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(resources,indent=2))

if __name__=='__main__':main()
