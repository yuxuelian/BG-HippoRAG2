#!/usr/bin/env python3
"""Full MuSiQue D02 offline audit; frozen predictions only, zero network/model calls."""
from pathlib import Path
from collections import Counter
import hashlib,json
import numpy as np
from scipy.stats import binomtest,wilcoxon
import pyarrow.parquet as pq

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=ROOT/'experiment/experiment_results/diagnosis/D02-r1'
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def paired(a,b):
    result={}
    for metric in ('em','f1'):
        d=np.array([x[metric]-y[metric] for x,y in zip(a,b)])
        rng=np.random.default_rng(42);boots=[]
        for _ in range(100):boots.extend((d[rng.integers(0,len(d),(100,len(d)))].mean(axis=1)*100).tolist())
        w=int((d>1e-12).sum());l=int((d< -1e-12).sum())
        p=binomtest(w,w+l,.5).pvalue if metric=='em' and w+l else (float(wilcoxon(d).pvalue) if metric=='f1' and np.any(d) else 1.)
        result[metric]={'delta_pp':float(d.mean()*100),'ci95_pp':np.quantile(boots,[.025,.975]).tolist(),'wins':w,'losses':l,'ties':len(d)-w-l,'p_raw':p}
    return result

def main():
    if OWNER not in Path(__file__).resolve().parents:raise ValueError('Use owned analysis')
    dest=OWNER/'full-diagnosis'
    if dest.exists():raise FileExistsError('Preserve existing audit')
    folder=OWNER/'musique';s=load(folder/'summary-1000.json');cp=load(folder/'contract.json');fp=digest(cp)
    a=s['iterative']['per_item'];base=s['baseline']['per_item'];static=s['static_rerank_comparator']['per_item'];ids=[r['id'] for r in a]
    runtime=ROOT/'experiment/shared/01_corpora/musique/runtime.jsonl';canonical=[json.loads(l)['id'] for l in runtime.read_text().splitlines()]
    assert ids==canonical and len(set(ids))==len(ids)==1000 and s['contract_sha256']==fp
    assert s['completed']==1000 and s['failed']==s['duplicates']==0
    source=ROOT/'experiment/experiment_results/sef-protected-comparison-full-01/musique/dcd-dense-sef';bcp=load(source/'contract.json')
    stroot=ROOT/'experiment/experiment_results/diagnosis/D01/musique/unified-rerank';stcp=load(stroot.parent/'contract.json')
    index=Path(load(ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full/dcd-all/musique/run-contract.json')['index_root'])
    texts={}
    for shard in (index/'chunk_embeddings').glob('*.parquet'):texts.update({r['hash_id']:r['content'] for r in pq.read_table(shard,columns=['hash_id','content']).to_pylist()})
    gold={}
    for l in (ROOT/'experiment/shared/00_1000_query/musique.official_gold_evidence.jsonl').read_text().splitlines():
        r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
    mechanism=[];changed=[];rejections=Counter();entities=Counter();allrows={};static_mismatch=[];actual_usage=Counter();requests=Counter()
    for i,x,b,st in zip(ids,a,base,static):
        r=load(folder/'items'/f'{i}.json');br=load(source/'items'/f'{i}.json');sr=load(stroot/'items'/f'{i}.json');allrows[i]=r
        assert r['status']=='success' and r['fingerprint']==fp and r['query_id']==i
        assert br['fingerprint']==digest(bcp) and sr['fingerprint']==digest(stcp)
        assert r['question']==br['question']==sr['question']
        keys=r['keys'];assert keys==[t['selected'] for t in r['trace']] and set(keys)==set(br['keys'])==set(sr['keys']) and len(keys)==len(set(keys))
        assert int(gold[i]<=set(keys))==x['fcr']==b['fcr']==st['fcr']
        original_static=r['trace'][0]['static']
        if original_static!=sr['keys']:static_mismatch.append(i)
        for t in r['trace'][1:]:
            if t['activated']:
                allowed={f['quote'] for f in r['facts'] if f['passage_id'] in t['selected_prefix']}
                assert set(t['grounded_quotes'])<=allowed
                assert t['selected_prefix']==keys[:t['step']]
                entities.update(t['frontier_entities'])
        for f in r['facts']:
            assert f['quote'] in texts[f['passage_id']]
            assert all(f[k].casefold() in f['quote'].casefold() for k in ('subject','object'))
        rejections.update(f['reason'] for f in r['rejected_facts'])
        active=sum(bool(t.get('activated')) for t in r['trace']);effective=sum(t['selected']!=next(k for k in original_static if k in t['remaining']) for t in r['trace'][1:])
        def positions(k):
            p=[j+1 for j,key in enumerate(k) if key in gold[i]]
            return {'gold_positions':p,'last_gold_position':max(p) if gold[i]<=set(k) else None,'span':max(p)-min(p) if len(p)>1 else 0,'full5':int(gold[i]<=set(k[:5]))}
        bp=positions(br['keys']);ap=positions(keys);sp=positions(sr['keys'])
        m={'id':i,'hop':int(i[0]),'active_steps':active,'active':bool(active),'effective_steps':effective,'changed_internal_static':keys!=original_static,'changed_historical_static':keys!=sr['keys'],
           'static_mismatch':original_static!=sr['keys'],'fact_count':len(r['facts']),'rejected_count':len(r['rejected_facts']),'avg_k':len(keys),'baseline':bp,'iterative':ap,'static':sp,'full_chain':bool(x['fcr']),
           'delta_f1_vs_dcf':x['f1']-b['f1'],'delta_f1_vs_static':x['f1']-st['f1'],'delta_em_vs_dcf':x['em']-b['em'],'delta_em_vs_static':x['em']-st['em']}
        mechanism.append(m)
        if abs(m['delta_f1_vs_dcf'])>1e-12 or abs(m['delta_f1_vs_static'])>1e-12 or m['delta_em_vs_dcf'] or m['delta_em_vs_static']:
            changed.append({**m,'question':r['question'],'answer_dcf':br['answer'],'answer_static':sr['answer'],'answer_iterative':r['answer'],
                'titles_dcf':[texts[k].split('\n',1)[0] for k in br['keys']],'titles_iterative':[texts[k].split('\n',1)[0] for k in keys],
                'frontier_entities':list(dict.fromkeys(e for t in r['trace'][1:] for e in t['frontier_entities'])),
                'facts':r['facts'],'trace':r['trace'],'context_dcf':[texts[k] for k in br['keys']],'context_iterative':[texts[k] for k in keys]})
    # Independent aggregate recomputation using current evaluator, same offline answer sidecar.
    from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
    answers={}
    for l in (ROOT/'experiment/shared/00_1000_query/musique.jsonl').read_text().splitlines():
        r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
    for metric,evaluator in [('em',QAExactMatch()),('f1',QAF1Score())]:
        computed=evaluator.calculate_metric_scores([answers[i] for i in ids],[allrows[i]['answer'] for i in ids])[1]
        field='ExactMatch' if metric=='em' else 'F1'
        assert all(abs(v[field]-x[metric])<1e-12 for v,x in zip(computed,a))
    for kind in ('extract','qa','recovery'):
        for p in (folder/f'{kind}-requests').glob('*.json'):
            r=load(p);assert r['status']=='responded' and r['http_status']==200
            u=json.loads(r['raw'])['usage'];requests[kind]+=1
            for k,v in u.items():
                if k in ('prompt_tokens','completion_tokens','total_tokens'):actual_usage[k]+=v
    for p in (folder/'rerank-requests').glob('*/*.json'):
        r=load(p);assert r['status']=='responded' and r['http_status']==200;requests['rerank']+=1
    comparisons={'vs_dcf':paired(a,base),'vs_static':paired(a,static)}
    for metric in ('em','f1'):
        fam=sorted([c[metric] for c in comparisons.values()],key=lambda t:t['p_raw']);prev=0
        for j,t in enumerate(fam):prev=max(prev,min(1,t['p_raw']*(len(fam)-j)));t['p_holm_two_comparators']=prev
    groups={}
    subsets={'prefix100':mechanism[:100],'suffix900':mechanism[100:],'active':[m for m in mechanism if m['active']],'inactive':[m for m in mechanism if not m['active']],
        'changed_internal_static':[m for m in mechanism if m['changed_internal_static']],'same_internal_static':[m for m in mechanism if not m['changed_internal_static']],
        'full_chain':[m for m in mechanism if m['full_chain']],'incomplete_chain':[m for m in mechanism if not m['full_chain']],
        'no_valid_facts':[m for m in mechanism if not m['fact_count']]}
    for h in (2,3,4):subsets[f'hop{h}']=[m for m in mechanism if m['hop']==h]
    subsets['full5_lost']=[m for m in mechanism if m['baseline']['full5'] and not m['iterative']['full5']]
    subsets['full5_gained']=[m for m in mechanism if not m['baseline']['full5'] and m['iterative']['full5']]
    subsets['full5_both']=[m for m in mechanism if m['baseline']['full5'] and m['iterative']['full5']]
    subsets['full5_neither']=[m for m in mechanism if not m['baseline']['full5'] and not m['iterative']['full5']]
    for name,rows in subsets.items():
        n=len(rows)
        groups[name]={'n':n,'delta_f1_vs_dcf_pp':100*sum(m['delta_f1_vs_dcf'] for m in rows)/n if n else None,'delta_f1_vs_static_pp':100*sum(m['delta_f1_vs_static'] for m in rows)/n if n else None,
             'delta_em_vs_dcf_pp':100*sum(m['delta_em_vs_dcf'] for m in rows)/n if n else None,'delta_em_vs_static_pp':100*sum(m['delta_em_vs_static'] for m in rows)/n if n else None,
             'f1_total_contribution_vs_dcf_pp':sum(m['delta_f1_vs_dcf'] for m in rows)/10}
    position_summary={}
    for k in ('baseline','iterative','static'):
        full=[m[k] for m in mechanism if m['full_chain']]
        position_summary[k]={'avg_last_gold_position_full':float(np.mean([p['last_gold_position'] for p in full])),'avg_gold_span_full':float(np.mean([p['span'] for p in full])),
            'full5_count':sum(m[k]['full5'] for m in mechanism)}
    result={'scope':'full1000 offline diagnosis; exploratory groups are not causal; no new model calls','summary_path':str(folder/'summary-1000.json'),'summary_sha256':sha(folder/'summary-1000.json'),
         'comparisons':comparisons,'groups':groups,'position_summary':position_summary,'mechanism':mechanism,'rejection_reasons':dict(rejections),'top_frontier_entities':entities.most_common(30),
         'static_mismatch_ids':static_mismatch,'calls':dict(requests),'actual_usage':dict(actual_usage),'selection':'hold_not_promote',
         'checks':'1000 canonical unique IDs, fingerprints, original passage sets, selected-prefix-only quotes, literal grounding, EM/F1 recompute, HTTP ledgers passed'}
    dest.mkdir();(dest/'diagnostics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');(dest/'changed-cases.json').write_text(json.dumps(changed,ensure_ascii=False,indent=2)+'\n')
    lines=['# D02-r1 MuSiQue全量1000题诊断','',result['checks'],'',
        '| 方法 | EM% | F1% | ER% | FCR% | Recall@1% | Recall@2% | Recall@5% | Full@5% |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name,obj in [('原顺序',s['baseline']),('静态重排',s['static_rerank_comparator']),('迭代排序',s['iterative'])]:
        lines.append('| '+name+' | '+' | '.join(f'{100*obj[k]:.3f}' for k in ('em','f1','er','fcr','recall_at_1','recall_at_2','recall_at_5','full_support_at_5'))+' |')
    lines+=['','## 配对统计','', '10000次配对bootstrap，seed42；EM exact McNemar/binomial、F1双侧Wilcoxon；每指标2比较Holm校正。事后分析，不解释不显著为等效。','```json',json.dumps(comparisons,indent=2),'```',
        '', '## 分层（仅描述，不调参）','', '| 分组 | n | ΔEM vs原顺序 pp | ΔF1 vs原顺序 pp | ΔF1 vs静态 pp |','|---|---:|---:|---:|---:|']
    for name,g in groups.items():lines.append(f'| {name} | {g["n"]} | {g["delta_em_vs_dcf_pp"]} | {g["delta_f1_vs_dcf_pp"]} | {g["delta_f1_vs_static_pp"]} |')
    lines+=['','## 证据位置','```json',json.dumps(position_summary,indent=2),'```','', '## 机制/抽取与成本','',
        f'激活{sum(m["active"] for m in mechanism)}/1000；相对自身静态顺序改变{sum(m["changed_internal_static"] for m in mechanism)}题；历史静态差异{len(static_mismatch)}题。',
        f'合法事实{s["valid_facts"]}、拒绝{s["rejected_facts"]}，拒绝原因{dict(rejections)}。',
        'frontier实体频次按每步计数，并非独立问题数：','```json',json.dumps(entities.most_common(30),ensure_ascii=False,indent=2),'```',
        f'新增调用{dict(requests)}；实际LLM tokens {dict(actual_usage)}；最终QA平均输入token {s["avg_final_prompt_tokens"]}；抽取成本不可忽略。',
        '', '## 代表性退化（具体原因需结合原文，不作自动因果断言）']
    for r in sorted(changed,key=lambda r:r['delta_f1_vs_dcf'])[:8]:
        lines+=['',f'### `{r["id"]}`',r['question'],f'- 原答案：{r["answer_dcf"]}',f'- 迭代答案：{r["answer_iterative"]}',f'- F1差={r["delta_f1_vs_dcf"]:+.3f}；active={r["active"]}；frontier={r["frontier_entities"]}；fullchain={r["full_chain"]}。']
    lines+=['','## 结论','', '全量未重现前100题相对原顺序的正向收益，当前版本不晋升；summary中的passed仅表示未触发原预声明退化阈值，不代表方法有效。保持hold。',
        '本实现不是完整的关系依赖规划：question参数没有参与frontier实体优先级；多实体只作为拼接的query字符串，并非分支路径搜索；relation标签没有进入独立关系兼容性评分；静态首段固定，已选证据早期误导难撤销；常见属性词可重复占据frontier。需在训练/dev上注册新假设验证，不能依据本测试gold修规则。',
        '前部单段召回提升不等于完整链在前部集中；Full@5下降提示相关性排序可能提前单一线索而后移其他必要跳，位置关联仍需干预才能证明因果。',
        '当前比较含历史服务波动，微小静态得分差异另记录；不能把所有答案变化归为迭代机制。没有新模型调用，未修改运行输出、模型、参数或论文。']
    (dest/'REPORT.md').write_text('\n'.join(lines)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('mechanism','static_mismatch_ids')},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
