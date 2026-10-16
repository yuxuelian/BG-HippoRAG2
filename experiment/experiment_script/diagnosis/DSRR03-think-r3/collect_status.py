#!/usr/bin/env python3
"""Offline accounting including inherited success and failed/uncertain calls.

Never launches inference or treats failed items as a completed quality gate.
"""
from pathlib import Path
from collections import Counter
import hashlib,json
from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def main():
    if OWNER.name!='DSRR03-think-r3':raise ValueError('Execute owned analysis')
    result={'scope':'incomplete canonical100 audit; success-only metrics are descriptive, not gate pass','datasets':{}}
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;runtime=ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl';canonical=[json.loads(l)['id'] for l in runtime.read_text().splitlines()][:100]
        rows={p.stem:load(p) for p in (folder/'items').glob('*.json')};ok=[i for i in canonical if rows.get(i,{}).get('status')=='success'];failed=[i for i in canonical if rows.get(i,{}).get('status')=='failed'];missing=[i for i in canonical if i not in rows]
        d={'requested':100,'success':len(ok),'failed':len(failed),'missing':len(missing),'failed_items':{i:rows[i]['error'] for i in failed},'missing_ids':missing,'arms':{}}
        if ok:
            answers={};gold={}
            for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.jsonl').read_text().splitlines():
                r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
            for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines():
                r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
            for arm in ('off','dsrr'):
                em=QAExactMatch().calculate_metric_scores([answers[i] for i in ok],[rows[i]['arms'][arm]['answer'] for i in ok])[1]
                f1=QAF1Score().calculate_metric_scores([answers[i] for i in ok],[rows[i]['arms'][arm]['answer'] for i in ok])[1]
                per=[]
                for i,e,f in zip(ok,em,f1):
                    x=rows[i]['arms'][arm];keys={p['id'] for p in x['context']};g=gold[i];per.append({'id':i,'em':e['ExactMatch'],'f1':f['F1'],'er':len(keys&g)/len(g),'fcr':int(g<=keys)})
                d['arms'][arm]={'n':len(ok),**{k:sum(p[k] for p in per)/len(per) for k in ('em','f1','er','fcr')},'per_item':per,'rescue_rounds':sum(rows[i]['arms'][arm]['rescue_rounds'] for i in ok)}
        result['datasets'][ds]=d
    # Account by actual response-file origin, not duplicated inherited items.
    accounting={}
    for version in ('DSRR03-think','DSRR03-think-r1','DSRR03-think-r2','DSRR03-think-r3'):
        root=ROOT/'experiment/experiment_results/diagnosis'/version;states=Counter();usage=Counter();unfinished=[]
        for p in root.glob('*/planner-calls/*/*.json'):
            x=load(p);states[x.get('status','unknown')]+=1
            if 'metadata' in x:
                for k in ('prompt_tokens','completion_tokens','total_tokens'):usage[k]+=x['metadata'].get(k) or 0
            elif x.get('status')=='started':unfinished.append(str(p))
        accounting[version]={'planner_request_states':dict(states),'known_usage':dict(usage),'unknown_response_or_usage':unfinished}
    result['accounting']=accounting
    dest=OWNER/'offline-status';dest.mkdir(exist_ok=True);(dest/'statistics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    lines=['# thinking实验当前状态（非完整smoke100）','', '后台进程已退出；并非成功完成三集100。Hotpot100题有98成功/2失败，另外两集未启动。成功子集不能当完整100或泛化结论。',
           '| 数据集 | 成功/失败/未启动 | off EM/F1% | DSRR EM/F1% |','|---|---:|---:|---:|']
    for ds,d in result['datasets'].items():
        fmt=lambda a:f'{100*a["em"]:.2f}/{100*a["f1"]:.2f}'
        lines.append(f'| {ds} | {d["success"]}/{d["failed"]}/{d["missing"]} | {fmt(d["arms"]["off"]) if d["arms"] else "N/A"} | {fmt(d["arms"]["dsrr"]) if d["arms"] else "N/A"} |')
    lines+=['','失败项：']
    for d in result['datasets'].values():
        lines.extend(f'- `{i}`: {e}' for i,e in d['failed_items'].items())
    lines+=['','## 中断原因','', '模型thinking完成前触及预算，content为空不能使用reasoning当计划；汇总曾用100个gold对98答案、后又读取started请求的缺失metadata，均为runner统计缺陷。此次离线统计已正确区分状态，零新调用。',
            '此前用户只询问状态，连续多个版本重启产生额外调用；后续必须先核验预算与checkpoint，不能再直接从首题重复整个外部批次。已完成98题需要保留，两个失败的已发请求usage不完整，不能记作0成本。',
            '', '## 调用账本','```json',json.dumps(accounting,ensure_ascii=False,indent=2),'```']
    (dest/'REPORT.md').write_text('\n'.join(lines)+'\n');print({ds:(d['success'],d['failed'],d['missing'],{a:(v['em'],v['f1']) for a,v in d['arms'].items()}) for ds,d in result['datasets'].items()})
if __name__=='__main__':main()
