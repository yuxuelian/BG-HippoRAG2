#!/usr/bin/env python3
"""Recompute descriptive partial-only metrics; never marks an incomplete gate passed."""
from pathlib import Path
from collections import Counter
import hashlib,json
from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def main():
 if OWNER.name!='DP02':raise ValueError('Owned analysis')
 result={'scope':'incomplete smoke100 descriptive audit, NOT valid gate or unbiased sample','datasets':{}};allusage=Counter();allstates=Counter()
 for ds in ('hotpotqa','two_wiki','musique'):
  f=OWNER/ds;cp=load(f/'contract.json');canonical=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/ds/'runtime.jsonl').read_text().splitlines()][:100]
  rows=[]
  for i in canonical:
   p=f/'items'/f'{i}.json'
   if p.exists():
    r=load(p);assert r['status']=='success' and r['fingerprint']==digest(cp) and r['query_id']==i;rows.append(r)
  ids=[r['query_id'] for r in rows];answers={};gold={}
  for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.jsonl').read_text().splitlines():
   r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
  for l in (ROOT/'experiment/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines():
   r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
  arms={}
  for name in ('rescue0','rescue3'):
   em=QAExactMatch().calculate_metric_scores([answers[i] for i in ids],[r['arms'][name]['answer'] for r in rows])[1];f1=QAF1Score().calculate_metric_scores([answers[i] for i in ids],[r['arms'][name]['answer'] for r in rows])[1]
   per=[]
   for r,e,v in zip(rows,em,f1):
    g=gold[r['query_id']];keys=[p['id'] for p in r['arms'][name]['context']];per.append({'id':r['query_id'],'em':e['ExactMatch'],'f1':v['F1'],'er':len(g&set(keys))/len(g),'fcr':int(g<=set(keys))})
   arms[name]={k:sum(x[k] for x in per)/len(per) for k in ('em','f1','er','fcr')}
   arms[name].update({'n':len(rows),'rounds':sum(r['arms'][name]['rescue_rounds'] for r in rows),'completed_sequential':sum(r['arms'][name]['completed_sequential'] for r in rows),'per_item':per})
  prefix=0
  for i in canonical:
   if i not in ids:break
   prefix+=1
  external=Counter();plannerusage=Counter();invalid=[]
  for p in (f/'planner-requests').glob('*.json'):
   x=load(p);external['reused' if x.get('reused_from') else 'new_sent']+=1
   if x['status']=='responded':
    external['responses']+=1
    for k in ('prompt_tokens','completion_tokens','total_tokens'):plannerusage[k]+=x['metadata'].get(k,0)
    qs=json.loads(x['raw']).get('subquestions')
    if not isinstance(qs,list) or not 2<=len(qs)<=4:invalid.append({'id':p.stem,'raw':x['raw']})
   else:external['uncertain']+=1
  smoke_calls=[load(p) for p in (f/'planner-smoke100-calls').glob('*.json')]
  smoke=Counter(x['status'] for x in smoke_calls)
  localusage=Counter();localstates=Counter()
  for p in (f/'generation-requests').glob('*/*.json'):
   x=load(p);localstates[x['status']]+=1
   if x['status']=='responded':
    for k in ('prompt_tokens','completion_tokens','total_tokens'):localusage[k]+=x['metadata'].get(k,0)
  result['datasets'][ds]={'success':len(rows),'requested':100,'canonical_contiguous_prefix':prefix,'missing_ids':[i for i in canonical if i not in ids],
   'arms':arms,'external_plan_files':dict(external),'planner_usage_including_reuse':dict(plannerusage),'new_smoke100_external_calls':dict(smoke),
   'local_generation_states':dict(localstates),'local_generation_usage_all_attempts':dict(localusage),'invalid_plans':invalid}
  allusage.update(localusage);allstates.update(smoke)
 result['total_local_usage']=dict(allusage);result['total_smoke100_external_states']=dict(allstates)
 dest=OWNER/'partial-smoke100-statistics';dest.mkdir(exist_ok=True);(dest/'statistics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 lines=['# DP02未完成smoke100统计','', '三个数据集尚未完成100题；以下只统计现存success items，不能当有效smoke100或推广结论，可能有完成选择偏差。',
 '| 数据集 | success/目标 | 连续前缀 | rescue0 EM/F1% | rescue3 EM/F1% | rescue3 ER/FCR% |','|---|---:|---:|---:|---:|---:|']
 for ds,d in result['datasets'].items():
  a=d['arms']['rescue0'];b=d['arms']['rescue3'];lines.append(f'| {ds} | {d["success"]}/100 | {d["canonical_contiguous_prefix"]} | {100*a["em"]:.2f}/{100*a["f1"]:.2f} | {100*b["em"]:.2f}/{100*b["f1"]:.2f} | {100*b["er"]:.2f}/{100*b["fcr"]:.2f} |')
  lines+=['',f'{ds}：本次smoke100新增外部请求{d["new_smoke100_external_calls"]}；所有本机生成{d["local_generation_states"]}，usage={d["local_generation_usage_all_attempts"]}。']
 lines+=['','停止原因：Hotpot `5ae1ee6d5542997283cd22fd`分解只给1个子问题，违反当前2–4约束，ProtocolError终止队列；其他worker完成并落盘，因此success不是严格连续前缀。模型输出JSON合法但不满足数量协议。没有自动重试或跳过失败题。',
 '合理后续：对实际单跳问题允许显式direct/单步路线，或对数量违规进行一次有预算结构修复（需单独candidate与同prefix门禁）；不能复制同一句填满数量，也不能删除该题冒充100完整。当前本轮统计不修改策略或新增调用。']
 (dest/'REPORT.md').write_text('\n'.join(lines)+'\n');print(json.dumps({ds:{k:v for k,v in d.items() if k not in ('missing_ids','arms')} for ds,d in result['datasets'].items()},indent=2))
if __name__=='__main__':main()
