#!/usr/bin/env python3
"""Offline repair audit, preserve all prior D03 results."""
from pathlib import Path
from collections import Counter
import json
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
def main():
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/D03-r1':raise ValueError('Use owned copy')
    calls=Counter();usage=Counter();reasons=Counter();records=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        s=json.loads((OWNER/ds/'summary-10.json').read_text());assert s['completed']==10 and s['failed']==s['duplicates']==0
        assert s['baseline']['per_item']==s['iterative']['per_item']
        calls.update(s['calls']);reasons.update(s['reason_counts'])
        for u in s['actual_usage'].values():usage.update(u)
        for p in (OWNER/ds/'items').glob('*.json'):
            x=json.loads(p.read_text());assert x['keys']==x['original_keys'] and not x['trace']['accepted']
            records.append({'dataset':ds,'id':x['query_id'],'question':x['question'],'trace':x['trace']})
    lines=['# D03-r1修复验证','',
        '修复版本56f768f，回滚9ea0ddb。自然事实与forward/reverse遍历已分离；question描述性anchor通过带原文引文的binding映射到实体；非路径原位/无依据原序不变。7项独立虚构样例测试通过。',
        '', '实际三集各10题零接受/零交换，全部QA原序精确复用，指标相同：Hotpot60/78.67，2Wiki80/80，MuSiQue50/54。无verifier调用，说明真实路径构造尚未通过结构grounding，不能声称端到端修好或有效。hold_no_intervention，不扩100。',
        '', f'原因：{dict(reasons)}。',
        '', '主要限制：proposal模型仍把从Eiffel65查歌曲的自然事实Song→Eiffel65标forward，逆向协议没有被执行；部分quotes放到错误passage_id；iPad别名/引文内容并未完全逐字；多条件问题目标可能是路径中间实体而不是最后端点。本修复只处理表示方向和anchor，不为测试题新增条件分支/回跳规则。',
        '下一步需要先在独立开发集验证提议器遵守schema语义/证据ID、查询变量与过滤约束，再考虑重新设计逐槽位抽取；不建议继续仅修改长提示或放宽quote校验。保守拒绝是正确行为，但零干预不是算法成功。',
        '', f'资源：{dict(calls)}，tokens {dict(usage)}；0HTTP失败/新QA/reranker/SEF。未改D03结果、检索器、论文。']
    (OWNER/'REPORT.md').write_text('\n'.join(lines)+'\n')
    (OWNER/'repair-audit.json').write_text(json.dumps({'calls':dict(calls),'tokens':dict(usage),'reasons':dict(reasons),'records':records,'selection':'hold_no_intervention'},ensure_ascii=False,indent=2)+'\n')
    print(dict(calls),dict(usage),dict(reasons))
if __name__=='__main__':main()
