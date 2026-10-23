"""Rebuild only result sections from audited seed42 measurements; preserve user methods."""
import hashlib,json,re,shutil
from pathlib import Path
from common import ROOT

A=ROOT/'experiment2/sealed/full1000-three-datasets-v1'
P=Path('/home/kaibo/DCF-RAG/manuscript-zh-experiment2.tex')
DS=('hotpotqa','two_wiki','musique');NAMES=('HotpotQA','2Wiki','MuSiQue')

def main():
 audit=json.loads((A/'final-audit.json').read_text());D={d:audit['datasets'][d]['conditions'] for d in DS};S={d:audit['datasets'][d]['paired_statistics'] for d in DS}
 current=P.read_text();original=P.with_name('manuscript-zh.tex');original_hash=hashlib.sha256(original.read_bytes()).hexdigest()
 review=P.parent/'review/experiment2-seed42';review.mkdir(parents=True,exist_ok=True)
 h=hashlib.sha256(P.read_bytes()).hexdigest();snapshot=review/f'before-final-{h[:12]}.tex'
 if not snapshot.exists():shutil.copy2(P,snapshot)
 refs={n:re.search(r'(?m)^'+n+r'\s*&[^\n]*',current)[0] for n in ('CatRAG','PropRAG')}
 def metric(z):return [f'{100*z[k]:.1f}' for k in ('em','token_f1','final_recall','final_fcr')]
 def row(k,extra=()):return [v for d in DS for v in metric(D[d][k])+[f'{D[d][k][f]:.2f}' for f in extra]]
 def tab(label,caption,columns,rows,extra_header=None):
  count=len(columns);cols='l'+'|'.join('c'*count for _ in DS)
  header=' & '+' & '.join(r'\multicolumn{'+str(count)+'}{c'+('|' if i<2 else '')+'}{'+n+'}' for i,n in enumerate(NAMES))+r' \\'
  cm=''.join(r'\cmidrule(lr){'+f'{2+i*count}-{1+(i+1)*count}'+'}' for i in range(3))
  lines=[r'\begin{table}[H]',r'\centering',r'\scriptsize',r'\caption{'+caption+'}',r'\label{'+label+'}',r'\begin{adjustbox}{max width=\textwidth}',r'\begin{tabular}{'+cols+'}',r'\toprule']
  if extra_header:lines += [r'\multicolumn{'+str(1+3*count)+'}{c}{'+extra_header+r'} \\',r'\midrule']
  lines += [header,cm,'条件 & '+' & '.join(columns*3)+r' \\',r'\midrule']
  for name,cells in rows:
   lines.append(cells if name is None else name+' & '+' & '.join(cells)+r' \\')
  lines += [r'\bottomrule',r'\end{tabular}',r'\end{adjustbox}',r'\end{table}']
  return '\n'.join(lines)+'\n'
 def ci(key,title):
  return title+'：'+'；'.join(n+f"差值{100*S[d][key]['delta']:.1f}个百分点，95\\%区间[{100*S[d][key]['ci95'][0]:.1f},{100*S[d][key]['ci95'][1]:.1f}]，胜/平/负为{S[d][key]['wins']}/{S[d][key]['ties']}/{S[d][key]['losses']}" for d,n in zip(DS,NAMES))+'。\n'
 ems='、'.join(f'{100*D[d]["dense-egr"]["em"]:.1f}\\%' for d in DS)
 gains='、'.join(f'{100*(D[d]["dense-egr"]["em"]-D[d]["native5"]["em"]):.1f}' for d in DS)
 results=r'''\section{结果与分析}
\subsection{主比较}
表\ref{tab:main}报告本次seed=42各1000题的结果。CatRAG与PropRAG行按要求保留历史参考值，并非本次样本上的新测结果，不作同样本因果比较。
'''
 results+=tab('tab:main','主比较结果。\\\\Main comparison results.',['EM','F1','E-R','FCR'],[('HippoRAG2',row('native5')),(None,refs['CatRAG']),(None,refs['PropRAG']),(r'\proposed{}',row('dense-egr'))])
 results+=r'\proposed{}的EM分别为'+ems+'，相对Native5提高'+gains+'个百分点。\n\n'+ci('full_vs_native',r'\proposed{}相对HippoRAG2')
 results+=r'''\subsection{DCS与EGR模块分析}
表\ref{tab:ablation}给出模块开关和候选数量对照。Native10读取同一Native Top-20的前10段；Native-Matched读取与同题DCS初始段落数相同的原生排序前缀，不启用EGR。各库1000题均通过数量匹配核验。该控制匹配段落数，不匹配token数。
'''
 results+=tab('tab:ablation','模块消融与候选覆盖。\\\\Module ablation and candidate coverage.',['EM','F1','E-R','FCR','Initial K','Final K'],[(n,row(k,('initial_k','final_k'))) for n,k in [('Native5','native5'),('Native10','native10'),('Native-Matched','native-matched'),('DCS','dense'),('EGR','egr'),(r'\proposed{}','dense-egr')]])
 results+=ci('full_vs_egr','完整方法相对EGR')+'\n'+ci('dense_vs_matched','DCS相对Native-Matched')
 results+='DCS与完整方法分别调用Dense选择，其初始证据逐题完全一致数分别为'+ '、'.join(str(S[d]['same_initial_dcs_full'])+'/1000' for d in DS)+'。因此，不能将两条件差值描述为冻结全部候选的严格单变量效应。两条件均保留缓存Native前5段；最终答案还可能受QA、Gate与桥接路径影响。\n\n'
 results+=r'''\paragraph{共享Dense候选的来源控制}
表\ref{tab:dense-only-control}在每个数据集1000题上共享同次Dense Top-30召回与重排Top-5，分别生成Dense-Rerank5、DCS和等段落数Native-Matched三个分支；三个分支不启用EGR，分别调用相同生成服务。该补充实验单独报告，不覆盖主模块表。Dense-only固定5段，DCS融合后段落更多，其差异不是等token预算下的纯互补收益。
'''
 results+=tab('tab:dense-only-control','共享稠密候选的来源控制。\\\\Candidate-source controls with shared dense selection.',['EM','F1','E-R','FCR','Initial K'],[(n,[c for d in DS for c in metric(D[d]['dense-source-control'][k])+[f"{D[d]['dense-source-control'][k]['initial_k']:.2f}"]]) for n,k in [('Dense-Rerank5','dense-rerank5'),('Native-Matched','native-matched'),('DCS','dense')]])
 results+=ci('dense_control_vs_dense5','共享来源控制中DCS相对Dense-Rerank5')+ci('dense_control_vs_matched','共享来源控制中DCS相对Native-Matched')
 results+=r'''\subsection{EGR配对、Gate与最终校验器}
冻结起点配对直接复用Native5的确切答案与初始Top-5，三个数据集各1000题均按ID核验一致。该独立修复运行不等同于主模块表EGR，故指标可能不同。桥接仍能扩展最终证据，不能解释为固定最终上下文的纯生成收益。Gate以Native5答案错误为阳性。
'''
 paired=tab('tab:egr-analysis','冻结初始证据的EGR机制分析。\\\\EGR analysis with frozen initial evidence.',['EM','F1','E-R','FCR'],[('Native',row('native5')),('EGR',row('paired'))],'A. 冻结初始证据配对')
 # Preserve explicitly requested dataset-per-row Gate panel within same table.
 paired=paired.replace(r'\end{table}',r'\par\medskip'+'\n'+r'\begin{adjustbox}{max width=\textwidth}'+'\n'+r'\begin{tabular}{lcccccc}'+'\n'+r'\toprule'+'\n'+r'\multicolumn{7}{c}{B. Gate与最终校验器} \\'+'\n'+r'数据集 & 接管数 & Gate P & Gate R & 错题修复率 & 正确$\rightarrow$错误 & 校验器改答/改对/改错 \\'+'\n'+r'\midrule'+'\n'+'\n'.join(n+' & '+str(D[d]['paired']['gate']['routed'])+' & '+' & '.join(f"{D[d]['paired']['gate'][k]:.3f}" for k in ('precision','recall','repair_rate'))+' & '+str(D[d]['paired']['gate']['harm'])+' & '+'/'.join(map(str,D[d]['paired']['gate']['verifier']))+r' \\' for d,n in zip(DS,NAMES))+'\n'+r'\bottomrule'+'\n'+r'\end{tabular}'+'\n'+r'\end{adjustbox}'+'\n'+r'\end{table}')
 results+=paired+ci('frozen','冻结起点EGR相对Native5')
 results+=r'''\subsection{控制实验与参数敏感性}
表\ref{tab:control-sensitivity}比较全题整链、关闭桥接、同轨迹无最终校验和邻近参数配置。默认$k=3,n+2$引用主EGR运行，不重复计为独立实验。无最终校验分支从配对轨迹中提取校验前候选，其余记录保留同次答案；它不重新运行另一条随机链。存在校验事件时逐条核验前后答案，两个分支最终证据一致。
'''
 controls=[('EGR（默认$k=3,n+2$）','egr'),('全题整链','full-chain'),('EGR无补检索','egr-no-retrieval'),('EGR无最终校验（配对）','no-verifier'),('桥接Top-$k=1$','k1'),('桥接Top-$k=5$','k5'),('预算$n+1$','b1'),('预算$n+3$','b3')]
 results+=tab('tab:control-sensitivity','控制实验与参数敏感性。\\\\Control experiments and parameter sensitivity.',['EM','F1','E-R','FCR'],[(n,row(k)) for n,k in controls])
 results+=ci('verifier','同轨迹最终校验的EM增量')+'无最终校验分支不是一条独立在线运行，不据此推算关闭校验器后的完整调用成本。控制条件共享Native排序与分解，但初始QA独立执行，不宣称所有初始答案相同。敏感性结果仅检验预设参数邻域，未用于替换默认主结果。\n\n'
 results+=r'''\subsection{计算成本}\label{sec:cost}
表\ref{tab:cost}按各条件1000题的运行清单汇总QA客户端返回的逻辑调用和词元用量；断点恢复保留先前清单并累计新增调用，响应缓存命中仍计入逻辑用量。其不含OpenIE建库、DeepSeek分解、初始和桥接检索的事实过滤、嵌入与重排，不是端到端在线成本。共享模型服务并非独占，墙钟时间不用于方法加速比比较。
'''
 results+=tab('tab:cost','QA生成调用次数与词元用量。\\\\QA-generation calls and token usage.',['QA调用','输入token','输出token'],[(n,[c for d in DS for c in [str(D[d][k]['qa_usage']['completed']),f"{D[d][k]['qa_usage']['prompt_tokens']/1000:.1f}k",f"{D[d][k]['qa_usage']['completion_tokens']/1000:.1f}k"]]) for n,k in [('Native-Matched','native-matched'),('Native5','native5'),('EGR','egr'),(r'\proposed{}','dense-egr')]])
 results+='候选融合与按需修复存在调用和词元成本交换，不能由某一调用数减少推断所有资源消耗均下降。一次性索引成本独立报告，不重复加入QA用量。\n\n'
 results+=r'''\section{局限与展望}\label{sec:limits}
本次使用seed=42的三个固定1000题子集及各自封闭候选语料池，未执行FullWiki等大规模开放域实验。结果不能外推为开放域泛化或数据集无关性证明。CatRAG与PropRAG保留历史参考值，不是当前样本的同配置比较。

本次统一使用配置中的deepseek-flash按需分解，Native Top-20及成功分解在条件间共享；独立Dense选择仍存在少量候选差异。QA按各条件调用，服务负载和生成波动未被完全消除。相对历史实验，样本、重新抽取的索引及分解配置都可能影响结果，两次差值不能全部归因于随机抽样。仍需更多随机样本、重复运行和模型配置检验稳定性。

Gate采用字面匹配而非语义蕴含判断，可能遗漏需要修复的答案；最终校验也可能把正确候选改错。DCS的覆盖变化与答案收益不一一对应，不能只以证据召回推断问答收益。成本仅报告声明范围的调用与词元，不声称端到端加速。

\section{结论}\label{sec:conclusion}
'''
 results+='本次在三个seed=42各1000题子集上完成BG-HippoRAG2的模块、控制、敏感性和冻结起点配对复现。完整方法EM分别为'+ems+'，相对Native5提高'+gains+'个百分点。结果适用于声明的受控语料、模型与预算，候选来源与修复收益应结合配对区间解释，不能据单次复现认定性能与数据集无关。\n\n'
 start=current.index(r'\section{结果与分析}');end=current.index(r'\bibliography',start)
 final=current[:start]+results+current[end:]
 # Correct methods/model claims still inherited from concurrent edits.
 final=final.replace('DeepSeek-4.1-flash-1017','deepseek-flash')
 assert hashlib.sha256(original.read_bytes()).hexdigest()==original_hash,'original manuscript changed during rendering'
 assert P.read_text()==current,'target changed concurrently; refuse lost update'
 P.write_text(final)
 (review/'refill-audit.json').write_text(json.dumps({'archive':str(A),'original_manuscript_sha256':original_hash,'before_sha256':h,'before_path':str(snapshot),'after_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'preserved_external_rows':refs,'note':'original manuscript hash reflects separately edited current original; this tool never writes original'},ensure_ascii=False,indent=2))
 print(P)

if __name__=='__main__':main()
