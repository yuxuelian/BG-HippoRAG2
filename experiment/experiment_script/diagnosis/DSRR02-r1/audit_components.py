#!/usr/bin/env python3
"""Whole-component metrics; internals are diagnostic counters only."""
from pathlib import Path
import json
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def main():
    if OWNER.name!='DSRR02-r1':raise ValueError('Owned analysis')
    lines=['# DSRR整体组件验证','', '内部resolve/失败反馈/route视为整体实现，不作独立补丁收益归因。旧版DP02无完整component-off组，只作开发参照；新版off为同初始证据单次结构化QA。planner计划已完成缓存复用，零新外部调用，部署planner成本不能据此忽略。',
           '', '| 数据集 | n | 旧DSRR EM/F1 | 单次QA(off) | 新DSRR(on) | ΔF1 on-off pp | ΔF1 新-旧 pp | 状态 |','|---|---:|---:|---:|---:|---:|---:|---|']
    out={}
    for ds in ('hotpotqa','two_wiki','musique'):
        oldroot=ROOT/'experiment/experiment_results/diagnosis/DP02'/ds
        completed=[n for n in (1,10,100) if (OWNER/ds/f'summary-{n}.json').exists()]
        old100=oldroot/'summary-100.json'
        if not completed:
            if old100.exists():
                s=load(old100);o=s['arms']['rescue3'];out[ds]={'old_n100':{k:v for k,v in o.items() if k!='per_item'},'new':'pending'}
            continue
        n=max(completed);s=load(OWNER/ds/f'summary-{n}.json');old=load(oldroot/f'summary-{n}.json')['arms']['rescue3'];off=s['arms']['off'];new=s['arms']['dsrr']
        f=lambda x:f'{100*x["em"]:.2f}/{100*x["f1"]:.2f}'
        lines.append(f'| {ds} | {n} | {f(old)} | {f(off)} | {f(new)} | {s["delta_f1_pp"]:+.2f} | {100*(new["f1"]-old["f1"]):+.2f} | {s["decision"]} |')
        internals={'routes':{},'resolved_changed':0,'completion':new['completed_sequential'],'fallback':new['fallback'],'rescue_rounds':new['rescue_rounds']}
        for m in new['per_item']:
            r=load(OWNER/ds/'items'/f'{m["id"]}.json')['arms']['dsrr']
            for e in r['events']:
                if e['kind']=='route':
                    a=e['decision']['action'];internals['routes'][a]=internals['routes'].get(a,0)+1
                if e['kind']=='resolution':internals['resolved_changed']+=e['accepted']
        changed=[]
        for m,b in zip(new['per_item'],off['per_item']):
            if m['em']!=b['em'] or m['f1']!=b['f1']:
                r=load(OWNER/ds/'items'/f'{m["id"]}.json');changed.append({'id':m['id'],'question':r['question'],'off':r['arms']['off']['answer'],'on':r['arms']['dsrr']['answer'],'off_metrics':b,'on_metrics':m,'history':r['arms']['dsrr']['history'],'events':r['arms']['dsrr']['events']})
        out[ds]={'n':n,'summary':s,'old':old,'internal_diagnostics_not_ablation':internals,'changed_cases':changed}
        lines+=['',f'{ds}内部执行诊断（非补丁收益）：{internals}；本轮unique Qwen请求{s["generation_unique_requests"]}、usage{s["generation_usage"]}。','']
    lines+=['','仅1/10/100门禁，full未授权。指标小幅变化不证明显著提升；历史backend波动、旧与新提示差异均需如实说明。若退化按整体hold并逐题分析，不按gold修改子问题/答案。']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n');(OWNER/'audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print({ds:(v.get('n'),v.get('new')) for ds,v in out.items()})
if __name__=='__main__':main()
