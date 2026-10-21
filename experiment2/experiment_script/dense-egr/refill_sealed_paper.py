"""Render all online tables exclusively from sealed, full-count aggregates."""
import json,re
from pathlib import Path
A=Path('experiment2/sealed/full1000-three-datasets-v1');D=json.loads((A/'tables.json').read_text());P=Path('/home/kaibo/DCF-RAG/manuscript-zh-experiment2.tex');s=P.read_text();b=P.parent/'review/sealed-full1000';b.mkdir(parents=True,exist_ok=True);(b/'before.tex').write_text(s)
DS=['hotpotqa','two_wiki','musique'];names=['HotpotQA','2Wiki','MuSiQue']
def metrics(z):return ' & '.join('--' if k is None else f'{100*z[k]:.1f}' for k in ['em','token_f1',None,'final_recall','final_fcr'])
def table(label,caption,cols,head,rows):
 caption=caption.replace('。'+chr(92),'。'+chr(92)*2)
 return '\n'.join([r'\begin{table}[H]',r'\centering',r'\scriptsize',r'\caption{'+caption+'}',r'\label{'+label+'}',r'\begin{adjustbox}{max width=\textwidth}',r'\begin{tabular}{'+cols+'}',r'\toprule',head+r' \\',r'\midrule',*rows,r'\bottomrule',r'\end{tabular}',r'\end{adjustbox}',r'\end{table}'])
# External Cat/Prop references preserved explicitly, never substituted for Native5.
old=s[s.index(r'\label{tab:main}'):];refs={}
for name in ['CatRAG','PropRAG']:
 match=re.search(name+r'\s*\n(.*?)\\\\',old,re.S);cells=[x.strip() for x in match[1].split('&') if x.strip()];assert len(cells)==15
 for i in [2,7,12]:cells[i]='--'
 refs[name]=name+' & '+' & '.join(cells)+r' \\'
rows=[]
for name,key in [('HippoRAG2','native5'),('CatRAG',None),('PropRAG',None),(r'\proposed{}','dense-egr')]:rows.append(name+' & '+' & '.join(metrics(D[d][key]) for d in DS)+r' \\' if key else refs[name])
head='方法 & '+ ' & '.join(n+' EM & F1 & SF1 & E-R & FCR' for n in names)
main=table('tab:main','主比较结果。\\Main comparison results.','l'+'c'*15,head,rows)
rows=[]
for ds,n in zip(DS,names):
 for label,k in [('Native5','native5'),('Native10','native10'),('DCS','dense'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  z=D[ds][k]
  if k=='native10':v=f"N/A & N/A & N/A & {100*z['final_recall']:.1f} & {100*z['final_fcr']:.1f} & 10.00 & 10.00 & --"
  else:v=metrics(z)+f" & {z['initial_k']:.2f} & {z['final_k']:.2f} & {z['qa_usage']['completed']}"
  rows.append(n+' & '+label+' & '+v+r' \\')
ab=table('tab:ablation','DCS与EGR消融及候选覆盖。\\DCS and EGR ablation and candidate coverage.','ll'+'c'*8,'数据集 & 条件 & EM & F1 & SF1 & E-R & FCR & Initial K & Final K & QA调用',rows)
rows=[]
for ds,n in zip(DS,names):
 q=D[ds]['paired'];a=q['all'];z={'em':a['egr_em'],'token_f1':a['egr_f1'],'final_recall':q['final_recall'],'final_fcr':q['final_fcr']};rows += [n+' & Native & '+metrics(D[ds]['native5'])+r' \\',n+' & EGR & '+metrics(z)+r' \\']
rows += [r'\midrule',r'数据集 & 接管数 & Gate P & Gate R & 错题修复率 & 正确$\rightarrow$错误 & 校验器改答/改对/改错 \\']
for ds,n in zip(DS,names):
 g=D[ds]['paired']['gate'];rows.append(n+f" & {g['routed']} & {g['precision']:.3f} & {g['recall']:.3f} & {g['repair_rate']:.3f} & {g['harm']} & "+'/'.join(map(str,g['verifier']))+r' \\')
pa=table('tab:egr-analysis','冻结初始证据的EGR机制分析。\\EGR analysis with frozen initial evidence.','llccccc','数据集 & 条件 & EM & F1 & SF1 & E-R & FCR',rows)
rows=[]
for n,k in [('Native5','native5'),('全题整链','full-chain'),('EGR无补检索','egr-no-retrieval'),('EGR','egr'),('桥接Top-$k=1$','k1'),('桥接Top-$k=3$','egr'),('桥接Top-$k=5$','k5'),('预算$n+1$','b1'),('预算$n+2$','egr'),('预算$n+3$','b3')]:rows.append(n+' & '+' & '.join(metrics(D[d][k]) for d in DS)+r' \\')
ctl=table('tab:control-sensitivity','控制实验与参数敏感性。\\Control experiments and parameter sensitivity.','l'+'c'*15,head.replace('方法','设置'),rows)
rows=[]
for ds,n in zip(DS,names):
 for label,k in [('Native5','native5'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  z=D[ds][k];u=z['qa_usage'];rows.append(n+' & '+label+f" & {z['final_k']:.2f} & {u['completed']} & {u['prompt_tokens']/1000:.1f}k & {u['completion_tokens']/1000:.1f}k & {z['p95']:.1f} & "+metrics(z)+r' \\')
cost=table('tab:cost','QA生成成本与墙钟时间。\\QA-generation cost and wall-clock latency.','ll'+'c'*11,'数据集 & 条件 & Final K & QA调用 & 输入token & 输出token & P95/s & EM & F1 & SF1 & E-R & FCR',rows)
results=r'''\section{结果与分析}
\subsection{主比较}
表\ref{tab:main}报告三个数据集各1000题的结果。HippoRAG2对应未启用DCS与EGR的Native5，与表\ref{tab:ablation}的Native5为同一组预测与评分；CatRAG与PropRAG保留各自配置的独立参考结果，不作为同配置因果比较。SF1尚未评分，统一留空。
'''+main+r'''
\proposed{}的EM分别为62.8\%、64.7\%和39.3\%，相对Native5分别提高8.4、9.8和12.8个百分点。其FCR分别为94.0\%、81.5\%和52.0\%，支持链覆盖和答案质量均高于对应Native5。参考方法的索引与提示配置不同，PropRAG证据指标为Top-10，故不将参考行的差异归因于本文模块。
\subsection{DCS与EGR模块分析}
表\ref{tab:ablation}采用2$\times$2设计，Native10仅作为候选覆盖参照，不生成答案。QA调用为各条件的总调用数。
'''+ab+r'''
DCS与EGR均提高Native5的EM，两者组合在三个数据集上分别达到62.8\%、64.7\%和39.3\%。DCS追加去重后的候选，组合方法的平均初始证据规模仍小于10段；与仅EGR相比，候选补充减少了后续QA调用。该比较检验固定参数下的模块作用，不表示候选数越多必然越好。
\subsection{EGR配对、Gate与最终校验器}
表\ref{tab:egr-analysis}固定Native答案与初始Top-5，桥接检索仍可增加最终证据，因此不解释为固定最终上下文的纯生成收益。Gate统计以Native答案错误为阳性；校验器计数来自同一运行内的校验前后轨迹，不等同于关闭校验器的独立消融。
'''+pa+'\n'
for ds,n in zip(DS,names):
 a=D[ds]['paired']['all'];ci=a['delta_em_ci95'];results+=f"{n}配对EM由{100*a['baseline_em']:.1f}\\%变为{100*a['egr_em']:.1f}\\%，胜/平/负为{a['wins']}/{a['ties']}/{a['losses']}，差值95\\%置信区间为[{100*ci[0]:.1f},{100*ci[1]:.1f}]个百分点。\n"
results+=r'''\subsection{控制实验与参数敏感性}
表\ref{tab:control-sensitivity}比较全题整链、关闭桥接补检索以及桥接数量和轮数上限。$k=3$与$n+2$均引用默认EGR运行，不重复计为独立实验。
'''+ctl+r'''
全题整链未稳定优于门控EGR；关闭补检索后EM下降，说明增加推理步骤不能完全替代缺失证据。参数变化未呈单调收益，不据单次运行断言某一预算普遍最优。
\subsection{计算成本}\label{sec:cost}
表\ref{tab:cost}按每个条件的1000题汇总，k表示1000个token。QA用量为客户端实际返回值，不含建库、分解、事实过滤或裁判开销。P95为10查询线程下的逐题墙钟时间；2Wiki初始检索命中缓存，其他数据集为冷检索路径，因此时间列不用于跨数据集推断算法加速比。
'''+cost+r'''
与EGR相比，\proposed{}减少QA调用并提高EM，反映初始候选补充与按需修复之间的成本交换。公共离线建库成本独立报告，不重复计入逐题QA用量。
\section{局限与展望}\label{sec:limits}
实验采用受控封闭语料池，与FullWiki开放域检索的搜索空间不同。三个数据集各1000题的结果支持当前配置下的模块分析，不能直接外推至更大开放语料。

问题分解按数据集冻结：HotpotQA采用Qwen分解，另外两库复用历史DeepSeek分解。因此跨数据集差异同时受到任务和分解配置影响。后续可在统一分解配置下检验结论的稳定性。Gate依赖答案与证据的字面关系，不能保证关系蕴含；校验器也仍存在正确答案被改错的情况。

SF1需后续固定评分器，仅对EM=0的题目独立评分。缓存与冷检索的墙钟时间口径不同，完整效率比较还需统一缓存状态及服务负载，并分别报告嵌入、事实过滤与重排开销。

'''
a=s.index(r'\section{结果与分析}');end=s.index(r'\bibliography');s=s[:a]+results+s[end:]
# Replace sample-history paragraphs without overwriting unrelated methods/figures.
lines=s.splitlines()
for i,l in enumerate(lines):
 if '100题' in l:lines[i]='实验在三个数据集上各评估1000题，固定问题ID、顺序及对应封存语料；各条件的预测均以完整问题集合为分母。'
s='\n'.join(lines)+'\n'
# Abstracts are rewritten cohesively, not patched with historical batch descriptions.
abstract='多跳问答需要完整的支持证据及可靠的证据利用。本文提出BG-HippoRAG2，通过稠密候选补充（DCS）扩充Native检索结果，并以证据门控修复（EGR）按需触发联合链求解、断点桥接检索和最终校验。实验在HotpotQA、2WikiMultiHopQA和MuSiQue上各评估1000题，EM分别为62.8\\%、64.7\\%和39.3\\%，相对Native5提高8.4、9.8和12.8个百分点。模块消融、冻结初始起点配对、控制与参数实验刻画了候选覆盖、修复收益及QA生成成本之间的关系。'
s=re.sub(r'\\abstract\{.*?\}\n',lambda m:'\\abstract{'+abstract+'}\n',s,count=1,flags=re.S)
a=s.index('Multi-hop question answering requires');e=s.index(r'\begin{center}',a);s=s[:a]+'Multi-hop question answering requires complete supporting evidence and reliable evidence utilization. This paper presents BG-HippoRAG2, combining dense candidate supplementation with evidence-gated joint-chain repair, breakpoint retrieval, and final answer verification. Experiments evaluated 1000 questions on each of HotpotQA, 2WikiMultiHopQA, and MuSiQue. EM reached 62.8, 64.7, and 39.3, improving over Native5 by 8.4, 9.8, and 12.8 percentage points. Ablation, frozen-initial-state pairing, controls, and sensitivity analyses characterize evidence coverage, repair gains, and QA-generation cost.\n'+s[e:]
from group_paper_tables import transform
s=transform(s)
P.write_text(s);print(P)
