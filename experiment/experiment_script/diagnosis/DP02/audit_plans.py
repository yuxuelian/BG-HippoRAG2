#!/usr/bin/env python3
"""Offline decomposition/QA audit, including uncertain external requests."""
import json
from pathlib import Path
from collections import Counter
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def main():
    if OWNER.name!='DP02':raise ValueError('Owned copy')
    records={};plans=[];counts=Counter();usage=Counter()
    lines=['# DP02 DeepSeek分解＋Qwen QA初步验证','',
      'Hotpot/2Wiki各10完成；MuSiQue10协议中断，不能当质量结果。只planner收到原问题，QA/seed仍Qwen；初始context精确复用NR01-r2，补检索真实。分解提示亦改变，因此模型/提示混杂。',
      '', '| 数据集 | n | 旧Qwen分解rescue0 EM/F1 | 新DeepSeek rescue0 EM/F1 | 旧rescue3 EM/F1 | 新rescue3 EM/F1 |','|---|---:|---:|---:|---:|---:|']
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;requests=[(p,load(p)) for p in (folder/'planner-requests').glob('*.json')]
        for p,r in requests:
            counts['reused']+=bool(r.get('reused_from'));counts['new_started']+=not r.get('reused_from')
            if r['status']=='responded':
                counts['new_responded']+=not r.get('reused_from')
                if not r.get('reused_from'):usage.update({k:r['metadata'].get(k,0) for k in ('prompt_tokens','completion_tokens','total_tokens')})
                obj=json.loads(r['raw']);plans.append({'dataset':ds,'id':p.stem,'plan':obj,'reused':bool(r.get('reused_from'))})
            else:counts['uncertain']+=1
        stages=[n for n in (1,10) if (folder/f'summary-{n}.json').exists()]
        if not stages:continue
        n=max(stages);s=load(folder/f'summary-{n}.json');old=load(ROOT/'experiment/experiment_results/diagnosis/NR01-r2'/ds/f'summary-{n}.json')
        records[ds]={'completed_stage':n,'success_items':len(list((folder/'items').glob('*.json'))),'protocol_failure':(folder/'failed-10.json').exists(),'new':s,'old':old}
        fmt=lambda a:f'{100*a["em"]:.2f}/{100*a["f1"]:.2f}'
        lines.append(f'| {ds} | {n} | {fmt(old["arms"]["rescue0"])} | {fmt(s["arms"]["rescue0"])} | {fmt(old["arms"]["rescue3"])} | {fmt(s["arms"]["rescue3"])} |')
    lines+=['','## 外部预算和中断','',f'{dict(counts)}；已收到新外部响应usage {dict(usage)}。timeout请求可能已在provider执行/计费，未收到usage，不能算0成本。没有自动重试。批准27新调用，当前发出22、收到21、1不确定；未发余5。',
      '', 'MuSiQue ID `3hop1__109113_720914_41132`发生120秒read timeout，共4题success落盘，不把该部分聚合成10题结果；未来继续须先处理不确定请求或明确授权重试，并核验预算。共享配置timeout6000未传入QuestionPlanner（当前固定120），属服务适配缺口，不是分解质量回退。',
      '', '## 已见语义边界','',
      'Hotpot首题仍询问已给定的乐队成员，信息增量不足；不能认为DeepSeek保证精准解构。2Wiki有正向小样本信号，需逐题比较是否真关系修正或格式/后端波动；prompt同时变化，未隔离模型效果。',
      '当前selection hold；不扩大100或full。API密钥仅内存，不显示/保存/提交，共享配置未修改。']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n');(OWNER/'audit.json').write_text(json.dumps({'counts':dict(counts),'external_usage_received':dict(usage),'plans':plans,'records':records},ensure_ascii=False,indent=2)+'\n')
    print(dict(counts),dict(usage))
if __name__=='__main__':main()
