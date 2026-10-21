"""Backfill evaluated Native10/Matched only; no changes to historical baselines."""
import json,re
from pathlib import Path
A=Path('experiment/sealed/full1000-three-datasets-v1/native-controls-v2');D=json.loads((A/'summary.json').read_text());P=Path('/home/kaibo/DCF-RAG/manuscript-zh.tex');s=P.read_text();b=P.parent/'review/native-matched';b.mkdir(exist_ok=True);(b/'before-final-backfill.tex').write_text(s);datasets=['hotpotqa','two_wiki','musique']
def met(z):return [f"{100*z[k]:.1f}" if k else '--' for k in ['em','token_f1',None,'final_recall','final_fcr']]
for name,key in [('Native10','native10'),('Native-Matched','native-matched')]:
 lines=s.splitlines();n=0
 for i,l in enumerate(lines):
  if l.startswith(name+' &'):
   cells=[x.strip() for x in l[:-2].split('&')];assert l.endswith(r'\\')
   if len(cells)==16:vals=sum([met(D[d][key]) for d in datasets],[])
   elif len(cells)==7:vals=sum([[f"{D[d][key]['context_k']:.2f}"]*2 for d in datasets],[])
   else:raise ValueError('unexpected table row shape')
   lines[i]=name+' & '+' & '.join(vals)+r' \\';n+=1
 assert n==2;s='\n'.join(lines)+'\n'
s=s.replace('新增同快照对照固定原生Top-20和DCS候选，关闭EGR并使用相同QA流程。','两个新增条件共享已缓存的原生Top-20，关闭EGR并使用相同QA流程；DCS沿用既有运行结果，不重新生成。')
a=s.index(r'\paragraph{同快照候选来源对照}');end=s.index(r'\subsection{EGR配对、Gate与最终校验器}',a)
para=r'''\paragraph{等段落数候选来源对照}
DCS的逐题去重上下文数记为$K_q$，Native-Matched取原生缓存前$K_q$段。Native10的EM在三个数据集上分别为59.8\%、58.1\%和29.5\%，Native-Matched分别为56.2\%、55.5\%和29.1\%。既有DCS相对Native-Matched的EM差值分别为3.3、2.0和0.2个百分点，10000次配对bootstrap（seed 42）的95\%置信区间分别为[1.6,5.0]、[0.0,4.0]和[-1.9,2.3]个百分点；胜/平/负分别为54/925/21、62/896/42和61/880/59。MuSiQue未显示明确的答案质量优势，不能由证据覆盖提高直接推出问答质量提高。

该比较控制问题ID及逐题段落数，不控制等token预算。历史DCS的初始Native前5段与当前缓存逐题一致的数量分别为933、1000和910，因此前后两者并非在所有题目上共享相同初始检索快照，不能将全部差值严格归因为新增候选来源。Native5和DCS未因该补充对照重跑。Gold仅在生成完成后用于离线评价。
'''
s=s[:a]+para+s[end:]
# Add actual generation cost to existing grouped cost Panel A (four metrics/group).
pos=s.index(r'\label{tab:cost}');start=s.index(r'\midrule',s.index('条件 & QA调用',pos));insert=start+len(r'\midrule');rows=[]
for name,key in [('Native10','native10'),('Native-Matched','native-matched')]:
 vals=[]
 for d in datasets:
  z=D[d][key];vals += [str(z['qa_calls']),f"{z['prompt_tokens']/1000:.1f}k",f"{z['completion_tokens']/1000:.1f}k",f"{z['p95']:.1f}"]
 rows.append(name+' & '+' & '.join(vals)+r' \\')
s=s[:insert]+'\n'+'\n'.join(rows)+s[insert:]
s=s.replace('其他数据集为冷检索路径','其余原有条件为冷检索路径；补充的Native10和Native-Matched仅计缓存上下文上的QA生成耗时，不含已完成的检索缓存构建')
P.write_text(s);print(P)
