#!/usr/bin/env python3
"""Offline online-rescue audit; no inference, Gold only after finished stages."""
from pathlib import Path
import hashlib,json
from collections import Counter
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/NR01-r2':raise ValueError('Use owned analysis')
    lines=['# NR01-r2 真实在线双通道补检索门禁审计','',
        '初始两组共用Native15+独立Dense30重排5、Native前5和Dense全分支免SEF，其余Native独占候选用SEF .009。两组仅每步rescue轮数0/3不同；动态新seed真实查询共享封存索引，不是旧快照重放。',
        'QA/seed均结构化且thinking双false，精确tokenizer12030；QA9999，embedding12001/rerank12002，SEF12003专属lazy服务/step1742。SEF运行环境切到兼容Transformers5，模型权重不变。',
        '', '| 数据集 | n | rescue0 EM/F1 | rescue3 EM/F1 | ΔEM/F1 pp | 初始→最终ER/FCR% | 轮数 | 判定 |','|---|---:|---:|---:|---:|---:|---:|---|']
    records={};cases=[];counts=Counter();usage=Counter()
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;stages=[n for n in (1,10,100) if (folder/f'summary-{n}.json').exists()]
        if not stages:continue
        n=max(stages);s=load(folder/f'summary-{n}.json');fp=digest(load(folder/'contract.json'));ids=[r['id'] for r in s['arms']['rescue0']['per_item']]
        canonical=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()]
        assert ids==canonical[:n] and len(set(ids))==n and s['completed']==n and s['failed']==s['duplicates']==0
        errors=Counter();triggered=rescued=0;added=0;stop=Counter();changes=[];new_gold=0
        g={}
        for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines():
            r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');g[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
        for i,m0,m3 in zip(ids,s['arms']['rescue0']['per_item'],s['arms']['rescue3']['per_item']):
            r=load(folder/'items'/f'{i}.json');assert r['status']=='success' and r['fingerprint']==fp
            sel=r['initial_selection'];assert not sel['dense_filter_enabled'];assert not set(sel['dense_ids'])&set(sel['scored_ids'])
            a=r['arms']['rescue0'];b=r['arms']['rescue3'];initial={p['id'] for p in r['initial_context']};final={p['id'] for p in b['context']}
            assert initial<=final and len(final)==len(b['context'])
            new_gold+=len((final-initial)&g[i]);added+=len(final-initial)
            assert all(set(h['evidence_ids'])<=set(h['context_ids']) for h in b['history'])
            retrieval=[e for e in b['events'] if e['kind']=='retrieval']
            assert len(retrieval)==b['rescue_rounds'] and all(e['sef_enabled']is False for e in retrieval)
            if retrieval:triggered+=1
            if retrieval and b['completed_sequential'] and not a['completed_sequential']:rescued+=1
            if b['fallback']:stop[b.get('failure_reason','unknown')]+=1
            if a['answer']!=b['answer'] or m0['f1']!=m3['f1']:
                change={'dataset':ds,'id':i,'question':r['question'],'before':a['answer'],'after':b['answer'],'metrics0':m0,'metrics3':m3,
                    'history0':a['history'],'history3':b['history'],'fallback3':b['fallback'],'stop':b.get('failure_reason'),
                    'seeds':[{'seed':e['seed'],'new_ids':e['new_ids']} for e in retrieval],'context_before':r['initial_context'],'context_after':b['context']}
                cases.append(change);changes.append(change)
        a=s['arms']['rescue0'];b=s['arms']['rescue3']
        lines.append(f'| {ds} | {n} | {100*a["em"]:.2f}/{100*a["f1"]:.2f} | {100*b["em"]:.2f}/{100*b["f1"]:.2f} | {s["delta_em_pp"]:+.2f}/{s["delta_f1_pp"]:+.2f} | {100*b["initial_er"]:.2f}/{100*b["initial_fcr"]:.2f} → {100*b["er"]:.2f}/{100*b["fcr"]:.2f} | {b["rescue_rounds"]} | {s["decision"]} |')
        records[ds]={'n':n,'summary':str(folder/f'summary-{n}.json'),'triggered_questions':triggered,'sequential_recovered':rescued,'added_passages':added,'added_gold_passages':new_gold,
                     'stop_reasons':dict(stop),'decision':s['decision'],'generation_unique_requests':s['generation_unique_requests'],'generation_usage':s['generation_usage'],'retrieval_requests':s['retrieval_requests']}
        counts['generation_requests']+=s['generation_unique_requests'];counts['rescue_retrieval_requests']+=s['retrieval_requests'];usage.update(s['generation_usage'])
        lines+=['',f'{ds}：触发{triggered}题，逐步完成恢复{rescued}题，新增unique段落总{added}、新增gold passage {new_gold}，fallback停止原因{dict(stop)}。','']
    lines+=['','## 实际生成成本','',f'已完成阶段unique generation requests={dict(counts)}，usage={dict(usage)}；不含embedding/图recognition/reranker/SEF的全部GPU成本，不可称端到端总成本。相同完整payload跨arm复用，不按答案选择。',
       '', '## 逐题变化']
    for r in cases:
        lines+=['',f'### {r["dataset"]} `{r["id"]}`',r['question'],f'- {r["before"]} → {r["after"]}；F1 {r["metrics0"]["f1"]:.3f}→{r["metrics3"]["f1"]:.3f}；fallback3={r["fallback3"]}。',f'- seeds={r["seeds"]}。',f'- history3={r["history3"]}。']
    lines+=['','## 比较边界与决策','',
       '协议修复前NR01/r1失败不混入质量结果；r2只修动态引用enum与允许拒答带有效引用，不利用gold。1题仅接线，10题质量对rescue0的退化或零触发需hold；通过才自动100。当前selection hold，不改论文或自动promote。',
       '补检索完成率增加不等于EM/F1增加；gold覆盖与答案指标分层报告。新检索在PPR内部仍可能原生dense fallback，需要进一步记录内部recognition provenance，不能把全部Native结果伪称纯PPR。',
       '本轮以相同初始15+5/Native-only SEF做两组，不能与旧Native5/Native20冻结结果直接归因。full尚未授权。']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n');(OWNER/'audit.json').write_text(json.dumps({'records':records,'counts':dict(counts),'usage':dict(usage),'changed_cases':cases,'selection':'hold'},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'records':records,'counts':dict(counts),'usage':dict(usage)},indent=2))
if __name__=='__main__':main()
