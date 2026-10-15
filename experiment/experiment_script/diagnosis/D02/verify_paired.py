#!/usr/bin/env python3
"""Post-hoc offline verification of fixed D02 predictions; zero model calls."""
from pathlib import Path
import hashlib,json
import numpy as np
from scipy.stats import binomtest,wilcoxon
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=ROOT/'experiment/experiment_results/diagnosis/D02-r1'

def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def compare(c,b):
    assert [r['id'] for r in c]==[r['id'] for r in b]
    out={}
    for metric in ('em','f1'):
        a=np.array([r[metric] for r in c]);z=np.array([r[metric] for r in b]);d=a-z
        rng=np.random.default_rng(42);boots=d[rng.integers(0,len(d),size=(10000,len(d)))].mean(axis=1)*100
        wins=int(np.sum(d>1e-12));losses=int(np.sum(d< -1e-12))
        if metric=='em':p=binomtest(wins,wins+losses,.5).pvalue if wins+losses else 1.
        else:p=float(wilcoxon(d,zero_method='wilcox',alternative='two-sided',method='auto').pvalue) if np.any(d) else 1.
        out[metric]={'delta_pp':float(d.mean()*100),'bootstrap95_pp':np.quantile(boots,[.025,.975]).tolist(),'wins':wins,'losses':losses,'ties':len(d)-wins-losses,'p_raw':p}
    return out

def group_metrics(ids,c,b):
    c=[r for r in c if r['id'] in ids];b=[r for r in b if r['id'] in ids]
    return {'n':len(c),'iterative_em':sum(r['em'] for r in c)/len(c) if c else None,'iterative_f1':sum(r['f1'] for r in c)/len(c) if c else None,
            'delta_f1_pp':100*sum(x['f1']-y['f1'] for x,y in zip(c,b))/len(c) if c else None}

def main():
    if OWNER not in Path(__file__).resolve().parents:raise ValueError('Execute owned analysis copy')
    dest=OWNER/'paired-verification'
    if dest.exists() and any(dest.iterdir()):raise FileExistsError('Preserve previous verification')
    dest.mkdir(exist_ok=True);result={'scope':'post-hoc exploratory offline verification; no new QA, no promotion; CIs conditional on fixed predictions','datasets':{}}
    tests=[]
    for ds,n in [('hotpotqa',10),('two_wiki',10),('musique',100)]:
        folder=OWNER/ds;p=folder/f'summary-{n}.json';s=load(p);cp=load(folder/'contract.json');fp=digest(cp)
        c=s['iterative']['per_item'];b=s['baseline']['per_item'];st=s['static_rerank_comparator']['per_item'];rows=[];mapping_errors=[]
        ids=[r['id'] for r in c]
        runtime=ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl'
        canonical=[json.loads(l)['id'] for l in runtime.read_text().splitlines()]
        assert ids==canonical[:n] and len(set(ids))==n
        for i in ids:
            r=load(folder/'items'/f'{i}.json');assert r['status']=='success' and r['fingerprint']==fp and r['query_id']==i
            assert set(r['keys'])==set(r['original_keys']) and len(r['keys'])==len(r['original_keys'])
            staticpath=ROOT/'experiment/experiment_results/diagnosis/D01'/ds/'unified-rerank/items'/f'{i}.json'
            sr=load(staticpath);scp=load(staticpath.parents[2]/'contract.json');assert sr['fingerprint']==digest(scp)
            assert scp['generation']==cp['generation'] and scp['index_fingerprint']==cp['index_fingerprint']
            same=r['keys']==sr['keys']
            if r['trace'][0]['static']!=sr['keys']:mapping_errors.append(i)
            if same:assert r['payload_sha256']==sr['payload_sha256']
            # Check every conditional quotation comes exclusively from selected prefix facts.
            for t in r['trace'][1:]:
                if t['activated']:
                    allowed={f['quote'] for f in r['facts'] if f['passage_id'] in t['selected_prefix']}
                    assert set(t['grounded_quotes'])<=allowed
                    assert t['selected'] in t['remaining']
            rows.append({'id':i,'active':any(t.get('activated') for t in r['trace']),'same_static_order':same,'facts_valid':len(r['facts']),'facts_rejected':len(r['rejected_facts']),
                         'same_static_answer':r['answer']==sr['answer'],'frontier_steps':sum(bool(t.get('activated')) for t in r['trace'])})
        comparisons={'vs_dcf':compare(c,b),'vs_static':compare(c,st)}
        # Holm family: all 3 datasets x 2 comparator pairs, separately by metric.
        for pair,v in comparisons.items():
            for metric,test in v.items():tests.append((test,metric))
        groups={}
        for name,subset in [('active',{r['id'] for r in rows if r['active']}),('inactive',{r['id'] for r in rows if not r['active']}),
                            ('changed_static_order',{r['id'] for r in rows if not r['same_static_order']}),('unchanged_static_order',{r['id'] for r in rows if r['same_static_order']}),
                            ('full_chain',{r['id'] for r in c if r['fcr']}),('incomplete_chain',{r['id'] for r in c if not r['fcr']})]:
            groups[name]={'vs_static':group_metrics(subset,c,st),'vs_dcf':group_metrics(subset,c,b)}
        changed=[]
        for x,y in zip(c,st):
            if x['f1']!=y['f1'] or x['em']!=y['em']:
                r=load(folder/'items'/f'{x["id"]}.json');sr=load(ROOT/'experiment/experiment_results/diagnosis/D01'/ds/'unified-rerank/items'/f'{x["id"]}.json')
                changed.append({'id':x['id'],'question':r['question'],'static_answer':sr['answer'],'iterative_answer':r['answer'],'static':y,'iterative':x,'same_order':r['keys']==sr['keys']})
        result['datasets'][ds]={'n':n,'summary_path':str(p),'summary_sha256':sha(p),'comparisons':comparisons,'groups':groups,'mechanism_per_item':rows,'changed_vs_static':changed,
            'static_rerank_order_mismatch_ids':mapping_errors,'facts_valid':sum(r['facts_valid'] for r in rows),'facts_rejected':sum(r['facts_rejected'] for r in rows),'checks':'canonical IDs, success fingerprints, same evidence set, selected-prefix-only quotes passed; independently executed static ranking may differ (IDs recorded)' }
    for metric in ('em','f1'):
        family=sorted([t for t,m in tests if m==metric],key=lambda t:t['p_raw']);previous=0
        for i,t in enumerate(family):previous=max(previous,min(1,(len(family)-i)*t['p_raw']));t['p_holm_exploratory_family6']=previous
    (dest/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    lines=['# D02追加配对核验（离线，零新模型调用）','',
           '固定预测上的10000次配对bootstrap（seed42）；EM用精确McNemar对应binomial检验，F1用双侧Wilcoxon。每指标跨3集×2比较共6次作Holm校正；这是事后探索分析，不是新预注册验证。10题/100题样本量不同，不混合成统一总体。',
           '', '| 数据集 | n | 比较 | ΔEM pp | EM 95% CI | ΔF1 pp | F1 95% CI | F1 raw p | F1 Holm p |','|---|---:|---|---:|---|---:|---|---:|---:|']
    for ds,d in result['datasets'].items():
        for pair,v in d['comparisons'].items():
            e=v['em'];f=v['f1'];lines.append(f'| {ds} | {d["n"]} | {pair} | {e["delta_pp"]:+.3f} | {e["bootstrap95_pp"]} | {f["delta_pp"]:+.3f} | {f["bootstrap95_pp"]} | {f["p_raw"]:.4g} | {f["p_holm_exploratory_family6"]:.4g} |')
    lines+=['','## 机制分层（描述性，不作因果归因）']
    for ds,d in result['datasets'].items():
        lines+=['',f'### {ds}']
        for name,g in d['groups'].items():
            v=g['vs_static'];lines.append(f'- {name}: n={v["n"]}, 相对静态ΔF1={v["delta_f1_pp"]}pp。')
        lines.append(f'- 合法事实{d["facts_valid"]}，拒绝{d["facts_rejected"]}；{d["checks"]}。')
        lines.append(f'- D02首轮静态排序与历史D01不同ID：{d["static_rerank_order_mismatch_ids"]}；该比较不能严格归因为条件化步骤。')
        for r in d['changed_vs_static']:lines.append(f'- `{r["id"]}`：静态`{r["static_answer"]}` → 迭代`{r["iterative_answer"]}`；EM {r["static"]["em"]}→{r["iterative"]["em"]}，F1 {r["static"]["f1"]:.4f}→{r["iterative"]["f1"]:.4f}。')
    lines+=['','## 结论边界','', '证据集合与已选引文来源核验通过；2Wiki/MuSiQue各1题新静态排序与历史D01不同，需考虑reranker重启/浮点排序波动，不能声称完全相同静态起点。没有新生成样本，也没有改变模型或参数。统计不显著不能称等效；小样本及历史后端波动限制结论。若要执行D02全量，需明确批准范围（仅MuSiQue，或包含已知退化的Hotpot/2Wiki），泛泛“继续”不豁免门禁。']
    (dest/'REPORT.md').write_text('\n'.join(lines)+'\n');print(json.dumps({ds:d['comparisons'] for ds,d in result['datasets'].items()},indent=2))

if __name__=='__main__':main()
