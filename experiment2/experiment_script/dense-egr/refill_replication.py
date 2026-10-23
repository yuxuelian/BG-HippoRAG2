"""Evidence-bounded seed42 manuscript refresh. Preserve layout and external rows."""
import hashlib,json,re,shutil
from pathlib import Path
from common import ROOT,OUTPUT
from audit_replication import RUN,DS

P=Path('/home/kaibo/DCF-RAG/manuscript-zh-experiment2.tex')
ORIGINAL=P.with_name('manuscript-zh.tex')
REVIEW=P.parent/'review/experiment2-seed42'

def main():
 A=ROOT/'experiment2/sealed/full1000-three-datasets-v1'
 audit=json.loads((A/'final-audit.json').read_text());D={d:audit['datasets'][d]['conditions'] for d in DS}
 stats={d:audit['datasets'][d]['paired_statistics'] for d in DS}
 s=P.read_text();REVIEW.mkdir(parents=True,exist_ok=True)
 before=REVIEW/'manuscript-before.tex'
 if not before.exists():shutil.copy2(P,before)
 original_hash=hashlib.sha256(ORIGINAL.read_bytes()).hexdigest()
 def table_bounds(label):
  pos=s.index('\\label{'+label+'}');a=s.rfind('\\begin{table}',0,pos);b=s.index('\\end{table}',pos)+len('\\end{table}');return a,b
 def replace_table(label,rows):
  nonlocal s
  a,b=table_bounds(label);part=s[a:b]
  for name,cells in rows.items():
   pattern=r'(?m)^'+re.escape(name)+r'\s*&[^\n]*'
   replacement=name+' & '+' & '.join(cells)+r' \\'
   part,n=re.subn(pattern,lambda m:replacement,part)
   if n!=1:raise ValueError((label,name,n))
  s=s[:a]+part+s[b:]
 def metrics(z):return [f'{100*z[k]:.1f}' for k in ('em','token_f1','final_recall','final_fcr')]
 def row(key,extra=()):return [v for d in DS for v in metrics(D[d][key])+[f'{D[d][key][k]:.2f}' for k in extra]]
 # Verify preserved rows by exact bytes, including pre-existing values.
 a,b=table_bounds('tab:main');external={n:re.search(r'(?m)^'+n+r'\s*&[^\n]*',s[a:b])[0] for n in ('CatRAG','PropRAG')}
 replace_table('tab:main',{'HippoRAG2':row('native5'),r'\proposed{}':row('dense-egr')})
 replace_table('tab:ablation',{n:row(k,('initial_k','final_k')) for n,k in [('Native5','native5'),('Native-Matched','native-matched'),('DCS','dense'),('EGR','egr'),(r'\proposed{}','dense-egr')]})
 replace_table('tab:egr-analysis',{'Native':row('native5'),'EGR':row('paired'),**{name:[str(D[d]['paired']['gate']['routed'])]+[f"{D[d]['paired']['gate'][k]:.3f}" for k in ('precision','recall','repair_rate')]+[str(D[d]['paired']['gate']['harm']),'/'.join(map(str,D[d]['paired']['gate']['verifier']))] for d,name in zip(DS,('HotpotQA','2Wiki','MuSiQue'))}})
 replace_table('tab:control-sensitivity',{n:row(k) for n,k in [('EGR（默认$k=3,n+2$）','egr'),('全题整链','full-chain'),('EGR无补检索','egr-no-retrieval'),('EGR无最终校验（配对）','no-verifier'),('桥接Top-$k=1$','k1'),('桥接Top-$k=5$','k5'),('预算$n+1$','b1'),('预算$n+3$','b3')]})
 cost={}
 for name,k in [('Native-Matched','native-matched'),('Native5','native5'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  cost[name]=[v for d in DS for v in [str(D[d][k]['qa_usage']['completed']),f"{D[d][k]['qa_usage']['prompt_tokens']/1000:.1f}k",f"{D[d][k]['qa_usage']['completion_tokens']/1000:.1f}k"]]
 replace_table('tab:cost',cost)
 replace_table('tab:dense-only-control',{n:[cell for d in DS for cell in metrics(D[d]['dense-source-control'][k])+[f"{D[d]['dense-source-control'][k]['initial_k']:.2f}"]] for n,k in [('Dense-Rerank5','dense-rerank5'),('Native-Matched','native-matched'),('DCS','dense')]})
 builds=[audit['datasets'][d]['build'] for d in DS]
 cells={};total=[0]*7
 for name,z in zip(('HotpotQA','2Wiki','MuSiQue'),builds):
  o=z['openie'];values=[z['chunks'],o['requests'],o['billable_prompt_tokens'],o['billable_completion_tokens'],z['embedding']['texts'],z['resources']['index_bytes']/(2**20)]
  cells[name]=[str(values[0]),str(values[1]),f'{values[2]/1e6:.2f}M',f'{values[3]/1e6:.2f}M',str(values[4]),f'{values[5]:.0f}']
  for i,v in enumerate(values):total[i]+=v
 cells['合计']=[str(total[0]),str(total[1]),f'{total[2]/1e6:.2f}M',f'{total[3]/1e6:.2f}M',str(total[4]),f'{total[5]:.0f}']
 replace_table('tab:buildcost',cells)
 def percent(k):return '、'.join(f'{100*D[d][k]["em"]:.1f}\\%' for d in DS)
 def gains(a,b):return '、'.join(f'{100*(D[d][a]["em"]-D[d][b]["em"]):.1f}' for d in DS)
 def ci_line(label,key):
  return label+'：'+ '；'.join(name+f"差值{100*stats[d][key]['delta']:.1f}个百分点，95\\%区间[{100*stats[d][key]['ci95'][0]:.1f},{100*stats[d][key]['ci95'][1]:.1f}]，胜/平/负为{stats[d][key]['wins']}/{stats[d][key]['ties']}/{stats[d][key]['losses']}" for d,name in zip(DS,('HotpotQA','2Wiki','MuSiQue')))+'。'
 # Replace numeric result prose, preserving all sections/table positions.
 paragraphs=s.split('\n\n');out=[]
 for text in paragraphs:
  if '\\begin{table}' in text or '\\begin{tabular}' in text:
   # Separate adjacent prose before matching; table bodies are never prose.
   lead,sep,tail=text.partition('\\begin{table}')
   if sep and lead.strip():
    out.append(lead.rstrip());out.append(sep+tail);continue
   out.append(text);continue
  if text.startswith(r'\proposed{}的EM分别为'):
   text=r'\proposed{}的EM分别为'+percent('dense-egr')+'，相对Native5分别提高'+gains('dense-egr','native5')+'个百分点。其FCR分别为'+'、'.join(f'{100*D[d]["dense-egr"]["final_fcr"]:.1f}\\%' for d in DS)+'。结果仅对应本次seed=42抽样及声明的模型、语料配置。'
  elif text.startswith(r'\proposed{}相对HippoRAG2的EM差值'):text=ci_line(r'\proposed{}相对HippoRAG2','full_vs_native')
  elif text.startswith('各条件报告的EM均高于Native5'):
   text='模块条件的结果见表\\ref{tab:ablation}。'+ci_line('完整方法相对EGR','full_vs_egr')+' 本次DCS与完整方法分别调用候选融合；实际逐题初始证据一致数为'+'、'.join(str(stats[d]['same_initial_dcs_full'])+'/1000' for d in DS)+'，因此不能将其差值解释为严格固定全部初始候选的单变量比较。'
  elif text.startswith(r'\paragraph{等段落数候选来源对照}'):
   text=r'\paragraph{等段落数候选来源对照}'+'\nNative-Matched按同题DCS初始证据数量读取缓存Native Top-20的等长前缀，不启用EGR，不包含桥接新增段落。三库逐题数量匹配检查均通过；等段落数不等于等token数。'+ci_line('DCS相对Native-Matched','dense_vs_matched')
  elif text.startswith('该对照固定逐题Native前5段'):text='上述对照共享Native排序，但不保证独立Dense选择与完整方法逐题完全一致。Gold仅用于回答完成后的离线评分，不用于候选选择。'
  elif text.startswith('DCS相对Dense-Rerank5的EM差值'):
   z=stats['hotpotqa']['dense_control_vs_dense5'];text=f"HotpotQA共享Dense来源控制中，DCS相对Dense-Rerank5的EM差值为{100*z['delta']:.1f}个百分点，95\\%区间为[{100*z['ci95'][0]:.1f},{100*z['ci95'][1]:.1f}]，胜/平/负为{z['wins']}/{z['ties']}/{z['losses']}。该补充控制独立报告，不覆盖主模块表的候选与答案。"
  elif text.startswith(r'表\ref{tab:egr-analysis}直接复用'):
   text=r'表\ref{tab:egr-analysis}直接复用同一Native5答案及Top-5初始证据，再执行EGR修复；每库1000题的初始证据及基线答案逐条核验一致。该独立配对运行不等同于主模块表的EGR运行，故两表指标可能不同。桥接可扩展最终证据，因此不是固定最终上下文的纯生成对照。Gate以Native答案错误为阳性。无最终校验对照从同一次配对轨迹提取校验前答案，不额外运行随机链。'
  elif text.startswith('HotpotQA配对EM由'):
   text=ci_line('冻结初始状态配对','frozen')
  elif text.startswith('HotpotQA的控制与敏感性条件共享'):
   text='控制与敏感性条件共享问题分解与缓存Native Top-20前缀，但初始QA按各条件调用；不宣称所有初始答案逐字相同。默认参数仍为预设值，敏感性结果不用于择优替换主结果。完整数值见表\\ref{tab:control-sensitivity}。'
  elif text.startswith('冻结求解前缀的无最终校验对照'):
   text=ci_line('同轨迹最终校验的EM增量','verifier')+' 对未产生校验改答事件的题目保留同次运行答案；两分支共享最终证据，不据此推算关闭校验器的完整运行成本。'
  elif text.startswith(r'表\ref{tab:cost}按每个条件'):
   text=r'表\ref{tab:cost}按每个条件1000题的运行清单汇总QA客户端返回的调用次数与输入/输出词元。断点恢复保留先前清单并累加新增调用；响应缓存命中也计入逻辑调用。该口径不含OpenIE建库、DeepSeek问题分解、初始及桥接检索的事实过滤、嵌入与重排，不是端到端在线成本。共享服务的墙钟时间不用于方法加速比比较。'
  elif text.startswith(r'HotpotQA中，\proposed{}与EGR共享'):
   text='候选融合与按需修复之间存在调用及词元成本交换，不能由某项调用减少推断总资源消耗下降。QA成本与建库、分解及检索相关调用分别记录，完整账本见封存清单。'
  elif text.startswith('三个数据集均已在冻结Native排序'):
   text='本次复现实验固定seed=42的问题与Native Top-20缓存，问题分解采用统一DeepSeek配置，但完整方法与DCS的Dense选择仍独立执行。生成服务及索引抽取与历史实验可能存在差异，因此两次抽样结果的差别不能全部归因为随机样本。一次复现不能证明数据集无关性或普遍稳定性；仍需更多抽样、随机重复与模型配置验证。'
  elif text.startswith('模块收益在不同数据集上的强度'):
   text='模块收益及不确定区间均以本次结果为准，不继承历史显著性判断。Gate仅检查字面关系，最终校验也可能改变原本正确的答案；后续应在更多抽样及模型上核查稳健性。'
  elif text.startswith('在三个数据集各1000题、共享逐题初始排序'):
   text='在seed=42三个数据集各1000题的设置下，完整方法EM分别为'+percent('dense-egr')+'，相对Native5提高'+gains('dense-egr','native5')+'个百分点。候选来源及独立配对结果适用于所报告的闭合语料、模型与预算，不构成数据集无关性的证明。'
  out.append(text)
 s='\n\n'.join(out)
 # Line-based pass also catches prose immediately adjacent to table environments.
 lines=s.splitlines()
 for i,line in enumerate(lines):
  if line.startswith(r'表\ref{tab:main}报告'):
   lines[i]=r'表\ref{tab:main}报告三个数据集各1000题的结果。'+r'\proposed{}的EM分别为'+percent('dense-egr')+'，相对Native5提高'+gains('dense-egr','native5')+'个百分点。CatRAG和PropRAG为保留的历史参考行，不是本次样本新测结果。'
  elif line.startswith(r'表\ref{tab:egr-analysis}直接复用'):
   lines[i]=r'表\ref{tab:egr-analysis}复用同一Native5答案与初始Top-5，各1000题均逐ID核验；该配对是独立修复运行，不与主模块表EGR混同。桥接仍可扩展最终证据。无最终校验对照从同一配对轨迹提取校验前候选，未产生改答事件时保留同次答案。'
  elif line.startswith('HotpotQA配对EM由'):
   lines[i]=ci_line('冻结起点配对','frozen')
  elif line.startswith('2Wiki的83胜') or line.startswith('MuSiQue配对EM由'):lines[i]=''
  elif line.startswith('HotpotQA的控制与敏感性条件共享'):
   lines[i]='各控制与敏感性条件共享缓存Native Top-5和问题分解，但初始QA独立执行，不能宣称相同初始答案。默认参数预先固定，不根据敏感性结果择优回填。数值见表'+r'\ref{tab:control-sensitivity}。'
  elif line.startswith(r'HotpotQA中，\proposed{}与EGR共享'):
   lines[i]='各条件调用与词元成本见表'+r'\ref{tab:cost}。'+'QA用量取自对应运行清单，不含分解、建库及检索事实过滤开销；不能由调用减少推出整体成本下降。'
  elif line.startswith('HotpotQA中，DCS相对Dense-Rerank5') or line.startswith('2Wiki中，DCS相对Dense-Rerank5') or line.startswith('MuSiQue中，DCS相对Dense-Rerank5'):
   ds={'HotpotQA':'hotpotqa','2Wiki':'two_wiki','MuSiQue':'musique'}[line.split('中，')[0]]
   z=stats[ds]['dense_control_vs_dense5'];zz=stats[ds]['dense_control_vs_matched']
   lines[i]=f"{line.split('中，')[0]}共享来源控制中，DCS相对Dense-Rerank5的EM差值为{100*z['delta']:.1f}个百分点，95\\%区间[{100*z['ci95'][0]:.1f},{100*z['ci95'][1]:.1f}]，胜/平/负为{z['wins']}/{z['ties']}/{z['losses']}；相对Native-Matched差值为{100*zz['delta']:.1f}个百分点，95\\%区间[{100*zz['ci95'][0]:.1f},{100*zz['ci95'][1]:.1f}]。"
  elif line.startswith(r'表\ref{tab:dense-only-control}在三个数据集'):
   lines[i]=r'表\ref{tab:dense-only-control}在三个数据集各1000题上共享同次Dense Top-30召回与重排Top-5，分别形成Dense-Rerank5、DCS及等段落数Native-Matched，不启用EGR。三个分支独立调用相同QA服务，补充结果不覆盖主模块表。'
 s='\n'.join(lines)+'\n'
 # Replace runtime protocol and data/provenance paragraphs explicitly.
 start=s.index('为减少重复调用模型');end=s.index(r'\section{实验}',start)
 s=s[:start]+'''本次实验使用seed=42的固定题目顺序。首次需要初始检索时执行Native检索并按问题ID缓存完整有序Top-20；后续条件校验索引与检索身份后读取所需前缀，Native5使用前5段，Native10使用前10段，Native-Matched使用与同题DCS初始段落数一致的前缀。缓存回写仅更新缓存字段，不改变原问题、答案或上下文。

问题分解不是全量预处理：只有实际触发EGR并需要子问题且缺少有效缓存时，才按指定提示词调用配置中的deepseek-flash。首轮完整方法触发分解841题（HotpotQA118、2Wiki234、MuSiQue489），后续条件只补齐首次需要分解的题目；全题整链使全部3000题最终具备缓存。每题只有一份成功分解，外部请求共3083次，其中83次为失败尝试；成功缓存后复用，不按条件重复生成。分解只接收问题文本，不接收参考答案、支持事实或检索上下文。

Native排序与分解是共享输入；独立条件仍分别执行QA和Dense选择，不能将逻辑调用的缓存复用描述为固定初始答案。冻结证据配对另行复用Native5的确切答案和初始Top-5，并独立记录修复结果。每个条件先通过固定首题启动验证，再按操作者授权跳过100题门槛执行1000题；三个数据集和条件均串行，进程内10线程，失败项断点恢复。

'''+s[end:]
 s=s.replace('DeepSeek-4.1-flash-1017','deepseek-flash').replace(r'\ref{label:index-build}',r'\ref{sec:index-build}')
 s=re.sub(r'实验采用HotpotQA、2WikiMultiHopQA和MuSiQue，各按seed=42.*?\n\n',lambda m:'实验采用HotpotQA distractor validation、2WikiMultiHopQA dev和MuSiQue answerable dev。按共享随机数生成器依次对MuSiQue、2Wiki、HotpotQA无放回抽样2000题（seed=42），本次各取抽样结果前1000题，固定ID和顺序。语料由各1000题全部候选上下文汇总并按标题与正文去重，段落数分别为9819、6375和11515。每个段落以标题和正文构成完整索引块；建库与推理不使用答案或官方支持标注。CatRAG和PropRAG行按用户要求保留历史参考值，不是本次seed=42样本上的新测结果，也不宣称共享本次语料或索引。\n\n',s,count=1,flags=re.S)
 s=re.sub(r'CatRAG、PropRAG这两个基线.*?\n\n','CatRAG与PropRAG在本稿中仅保留历史参考数值，其专用建库流程未在本次复现中重跑，不纳入当前索引共享或同样本公平比较的声称。\n\n',s,count=1,flags=re.S)
 # Correct stronger legacy claims outside result prose.
 s=s.replace('HippoRAG2、CatRAG、PropRAG与\\proposed{}使用相同语料池，并复用OpenIE抽取得到的命名实体和三元组。','本次HippoRAG2与\\proposed{}使用相同语料池及OpenIE实体、三元组。')
 s=s.replace('全部使用相同模型，索引库使用\\ref{sec:index-build}构建的。','本次重跑的条件使用相同生成模型和第\\ref{sec:index-build}节的索引；CatRAG、PropRAG仅作历史参考。')
 s=s.replace('三个数据集的各条件均共享逐题缓存Native排序、问题分解及对应证据上的初始答案，DCS与组合条件还共享完整融合候选，用于同起点的模块比较。','三个数据集的各条件共享逐题Native排序与问题分解；Dense选择及初始QA独立执行，候选漂移在审计报告中逐题记录。')
 s=s.replace('三个数据集的各预算条件均共享同一初始Top-5、初始答案与分解，仅改变声明的桥接数量或轮数预算。','三个数据集的预算条件共享初始Top-5与分解，但QA调用独立，故仍可能有生成波动。')
 s=s.replace('三个数据集的DCS与完整方法均共享每题相同的完整融合候选，Native-Matched取同一缓存Native排序的等长前缀；EGR及控制条件共享Native5初始答案。','Native-Matched按同题DCS段落数读取Native排序前缀；各条件独立生成答案，DCS与完整方法的初始候选一致性另行审计。')
 # Cohesive abstracts: no inherited numbers.
 abstract='本文在seed=42抽取的HotpotQA、2WikiMultiHopQA和MuSiQue各1000题上复现BG-HippoRAG2，方法结合稠密候选补充与证据门控桥接修复。完整方法的EM分别为'+percent('dense-egr')+'，相对Native5提高'+gains('dense-egr','native5')+'个百分点。模块、控制、敏感性及冻结证据配对实验报告候选覆盖、答案质量与调用成本。CatRAG与PropRAG保留历史参考值，不用于同样本因果比较；本次结果仅支持声明的受控语料与模型配置，不证明数据集无关性。'
 s=re.sub(r'\\abstract\{.*?\}\n',lambda m:'\\abstract{'+abstract+'}\n',s,count=1,flags=re.S)
 a=s.index('Multi-hop question answering requires');b=s.index(r'\begin{center}',a)
 ems=', '.join(f'{100*D[d]["dense-egr"]["em"]:.1f}' for d in DS);g=', '.join(f'{100*(D[d]["dense-egr"]["em"]-D[d]["native5"]["em"]):.1f}' for d in DS)
 s=s[:a]+f'This paper replicated BG-HippoRAG2 on 1000 seed-42 questions from each of HotpotQA, 2WikiMultiHopQA, and MuSiQue. The method combined dense candidate supplementation with evidence-gated bridge repair. Exact match reached {ems} percent, improving over Native5 by {g} percentage points. Module, control, sensitivity, and frozen-evidence paired experiments report evidence coverage, answer quality, and model-call cost. CatRAG and PropRAG retain historical reference values rather than new same-sample measurements. These results apply to the declared closed corpora and models and do not establish dataset independence.\n'+s[b:]
 for n,line in external.items():assert re.search(r'(?m)^'+n+r'\s*&[^\n]*',s)[0]==line
 assert hashlib.sha256(ORIGINAL.read_bytes()).hexdigest()==original_hash
 P.write_text(s)
 (REVIEW/'refill-audit.json').write_text(json.dumps({'archive':str(A),'original_manuscript_sha256':original_hash,'before_sha256':hashlib.sha256(before.read_bytes()).hexdigest(),'after_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'preserved_external_rows':external},ensure_ascii=False,indent=2))
 print(P)

if __name__=='__main__':main()
