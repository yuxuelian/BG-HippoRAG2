"""Independent offline full-result and dataset-cache audit; optional bounded manuscript refill."""
import argparse
import datetime
import hashlib
import json
import re
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[3]
OWNER=ROOT/'experiment/experiment_results/dense-egr/qwen-decomposer-control-20261023-v2'
SEALED=ROOT/'experiment/sealed/full1000-three-datasets-v1'


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def norm(s):return ' '.join(re.sub('[^a-z0-9 ]',' ',str(s).lower()).split())
def em(s,refs):return int(any(norm(s)==norm(x) for x in refs))
def hid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()


def audit():
    report={'datasets':{},'model_calls':0,'at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    for ds in ['hotpotqa','two_wiki','musique']:
        root=OWNER/ds;full=root/'full';m=read(full/'manifest.json');summary=read(full/'offline-metrics.json')
        assert m['status']=='complete' and m['completed']==1000 and summary['completed']==1000
        inputs=read(root/'runtime-input.json')['rows'];assert len(inputs)==1000
        cached=[json.loads(l) for l in (ROOT/'experiment/shared/00_1000_query'/(ds+'.jsonl')).open()]
        assert [x['id'] for x in cached]==[x['id'] for x in inputs]
        caches={r['id']:r for r in cached}
        gold={r['id']:r for r in map(json.loads,(SEALED/ds/'gold-evaluation-only.jsonl').read_text().splitlines())}
        deep={r['id']:r for r in (read(p) for p in (SEALED/ds/'runs/egr/items').glob('*.json'))}
        assert len(list((full/'items').glob('*.json')))==len(list((full/'plans').glob('*.json')))==1000
        copy_audit=read(full/'prefix-copy-audit.json');assert len(copy_audit)==200
        for x in copy_audit:
            assert sha(x['source'])==sha(x['destination'])==x['sha256']
            assert not Path(x['destination']).is_symlink()
            assert Path(x['source']).stat().st_ino!=Path(x['destination']).stat().st_ino
        answers=[];fcrs=[];ers=[];ks=[];diff=[];plans=[];routed=0
        for idx,row in enumerate(inputs):
            name=hashlib.sha256(row['id'].encode()).hexdigest()+'.json';p=full/'items'/name;pp=full/'plans'/name
            x=read(p);plan=read(pp);q=caches[row['id']]['qwen_decomposition_cache']
            assert x['id']==plan['id']==q['id']==row['id']
            assert x['status']==plan['status']=='success' and x['contract']==plan['contract']==m['contract']
            assert x['initial_context_ids']==row['context_ids']==deep[row['id']]['initial_context_ids']
            assert x['baseline_answer']==row['answer'] and x['native_sha256']==sha(x['native_source'])
            assert x['plan_sha256']==sha(pp)==q['decomposition_metadata']['source_plan_sha256']
            assert q['decomposed_questions']==plan['decomposed_questions']
            assert q['decomposition_metadata']['model']=='Qwen3.5-9B-AWQ-4bit'
            assert q['decomposition_metadata']['prompt_sha256']==hashlib.sha256(m['identity']['prompt'].encode()).hexdigest()
            assert q['decomposition_metadata']['gold_exposed_to_models'] is False
            assert x['routed']==deep[row['id']]['metadata']['egr_chain_called']
            if x['routed']:
                routed+=1
                event=next(e for e in x['trace']['events'] if e['kind']=='joint_request')
                payload=json.JSONDecoder().raw_decode(event['messages'][0]['content'].split('Input JSON:\n',1)[1])[0]
                assert payload['sub_queries']==plan['decomposed_questions'] and event['context_ids']==row['context_ids']
            else:assert x['answer']==row['answer'] and x['context_ids']==row['context_ids']
            g=gold[row['id']];official={hid(v['title']+'\n'+v['text']) for v in g['gold_evidence']['evidence']}
            value=em(x['answer'],g['answers']);answers.append(value)
            diff.append((row['id'],value-em(deep[row['id']]['answer'],g['answers'])))
            fcrs.append(int(official<=set(x['context_ids'])));ers.append(len(official&set(x['context_ids']))/len(official));ks.append(len(x['context_ids']));plans.append(plan)
        delta=np.array([x[1] for x in sorted(diff)]);rng=np.random.default_rng(42)
        samples=np.concatenate([delta[rng.integers(0,1000,(100,1000))].mean(1) for _ in range(100)])
        paired=dict(delta_pp=float(delta.mean()*100),ci95_pp=(np.quantile(samples,[.025,.975])*100).tolist(),wins=int((delta>0).sum()),ties=int((delta==0).sum()),losses=int((delta<0).sum()))
        for key,vec in [('em',answers),('evidence_recall',ers),('fcr',fcrs),('final_k',ks)]:
            assert abs(summary['means'][key]-np.mean(vec))<1e-12
        for key in ['delta_pp','wins','ties','losses']:assert paired[key]==summary['paired_qwen_minus_deepseek'][key]
        assert np.allclose(paired['ci95_pp'],summary['paired_qwen_minus_deepseek']['ci95_pp'])
        ca=read(full/'dataset-cache-writeback-audit.json');backup=[json.loads(l) for l in Path(ca['backup']).open()]
        assert ca['total_cached']==1000 and ca['after_sha256']==sha(ca['dataset_path'])
        for before,after in zip(backup,cached):
            assert {k:v for k,v in before.items() if k!='qwen_decomposition_cache'}=={k:v for k,v in after.items() if k!='qwen_decomposition_cache'}
        result=dict(n=1000,initial_evidence_and_answer_match=True,gate_match=True,cached=1000,copied_prefix_items=100,copied_prefix_plans=100,
                    summary=summary,independent_paired=paired,routed=routed,
                    decomposition_calls=sum(p['calls'] for p in plans),decomposition_recoveries=sum(p['calls']-1 for p in plans),
                    prefix_reruns=0,original_dataset_fields_unchanged=True)
        report['datasets'][ds]=result
    (OWNER/'full-independent-final-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return report


def refill(report):
    ds=['hotpotqa','two_wiki','musique'];runs=[report['datasets'][d]['summary'] for d in ds]
    cells=[]
    for r in runs:
        z=r['means'];cells.extend([f"{z['em']*100:.1f}",f"{z['fcr']*100:.1f}",f"{z['initial_k']:.2f}",f"{z['final_k']:.2f}"])
    textcells=' & '.join(cells)
    deltas='、'.join(f"{r['paired_qwen_minus_deepseek']['delta_pp']:.1f}" for r in runs)
    cis='、'.join('['+','.join(f'{v:.1f}' for v in r['paired_qwen_minus_deepseek']['ci95_pp'])+']' for r in runs)
    wins='、'.join('/'.join(str(r['paired_qwen_minus_deepseek'][k]) for k in ['wins','ties','losses']) for r in runs)
    paragraph=(r'为检验EGR收益是否依赖外部分解器，补充使用本地Qwen3.5-9B-AWQ-4bit生成问题分解的控制条件。该条件与DeepSeek分解条件共享逐题Native5证据、初始答案、问题ID、封存索引及EGR配置，分解器仅接收问题文本，生成的1--4个子问题与模型、提示及用量元数据按ID写回数据集缓存。Qwen分解条件相对DeepSeek分解条件的EM差值分别为'+deltas+r'个百分点，EM差值的95\%置信区间分别为'+cis+r'个百分点，胜/平/负分别为'+wins+r'。该对照报告本地分解协议替换后的端到端结果；两种分解提示与输出格式不完全相同，且后续生成独立执行，因此不将差值完全归因于分解模型权重，也不把区间跨0视为等效性证明。')
    for filename in ['manuscript-zh.tex','manuscript-zh-review-revised.tex']:
        p=ROOT.parent/filename;s=p.read_text();before=s
        pattern=r'^EGR(?:\(|（)Qwen[^\n]+$'
        found=re.findall(pattern,s,re.M);assert len(found)==1,(filename,found)
        label=found[0].split(' & ')[0]
        s=s.replace(found[0],label+' & '+textcells+r' \\')
        marker=r'\subsection{EGR门控与最终校验}'
        assert marker in s
        s=s.replace(marker,paragraph+'\n\n'+marker,1)
        old='共享模型服务可能带来轻微生成波动，不同分解器对EGR的影响也尚未在正文中系统报告。'
        assert old in s
        s=s.replace(old,'共享模型服务可能带来轻微生成波动。本文补充了Qwen与DeepSeek分解协议的三数据集控制，但单次结果仍不足以证明跨分解器的普遍稳定性。')
        s=re.sub(r'^% \[待补实验 E2\].*\n','',s,flags=re.M)
        # Leave all non-Qwen numeric table rows untouched.
        a=[l for l in before.splitlines() if ' & ' in l and not re.match(r'^EGR(?:\(|（)Qwen',l)]
        b=[l for l in s.splitlines() if ' & ' in l and not re.match(r'^EGR(?:\(|（)Qwen',l)]
        assert a==b
        backup=OWNER/'manuscript-backups'/filename;backup.parent.mkdir(exist_ok=True)
        assert not backup.exists();backup.write_text(before)
        p.write_text(s)
    (OWNER/'manuscript-refill-audit.json').write_text(json.dumps(dict(datasets=ds,qwen_cells=cells,paragraph=paragraph,other_table_rows_unchanged=True),ensure_ascii=False,indent=2))


def main():
    p=argparse.ArgumentParser();p.add_argument('--refill',action='store_true');a=p.parse_args()
    r=audit()
    if a.refill:refill(r)
    print(json.dumps({d:x['summary']['means'] for d,x in r['datasets'].items()},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
