"""Independent three-dataset Dense full audit and grouped manuscript table refresh."""
import hashlib,json,re
from pathlib import Path
from repair_p0_inplace import ROOT,A,read,hid
R=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022/dense-control'
P=ROOT.parent/'manuscript-zh.tex'
DS=['hotpotqa','two_wiki','musique']

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 results={};proof={}
 for ds in DS:
  root=R if ds=='hotpotqa' else R/ds;full=root/'full';m=read(full/'run-manifest.json');z=read(full/'offline-metrics.json');prior=read(root/'smoke-100/run-manifest.json')
  assert m['status']=='complete' and m['completed']==z['n']==1000 and m['contract']==prior['contract']
  inputs=read(A/ds/'p0-repair-input.json')['rows'];ids=[r['id'] for r in inputs];assert len(set(ids))==1000
  prefix=0
  for r in inputs:
   name=hashlib.sha256(r['id'].encode()).hexdigest()+'.json';p=full/'items'/name;x=read(p)
   assert x['id']==r['id'] and x['contract']==m['contract'] and x['status']=='success'
   assert not x.get('gold_exposed_to_models',False)
   v=x['variants'];assert v['dense-rerank5']['context_ids']==x['retrieval']['selected_ids']
   assert v['dcs']['context_ids']==list(dict.fromkeys(list(map(hid,r['native20'][:5]))+v['dense-rerank5']['context_ids']))
   assert v['native-matched']['context_ids']==list(map(hid,r['native20'][:len(v['dcs']['context_ids'])]))
   if prefix<100:
    original=root/'smoke-100/items'/name;assert sha(original)==sha(p) and original.stat().st_ino!=p.stat().st_ino;prefix+=1
  assert len(list((full/'items').glob('*.json')))==1000 and z['failed']==z['duplicate']==0
  results[ds]=z;proof[ds]={'status':'pass','n':1000,'copied_prefix_hashes':prefix,'prefix_reruns':0,'shared_selection_and_matched_prefix':1000,'metrics_sha256':sha(full/'offline-metrics.json')}
 s=P.read_text();start=s.rfind(r'\begin{table}',0,s.index(r'\label{tab:dense-only-control}'));end=s.index(r'\end{table}',start)+len(r'\end{table}')
 # Include existing intro/analysis so stale Hotpot-only scope is not left behind.
 intro_start=s.rfind('\n',0,s.rfind(r'表\ref{tab:dense-only-control}',0,start))+1
 nextsec=s.index(r'\subsection{EGR配对、Gate与最终校验器}',end)
 intro='表\\ref{tab:dense-only-control}在三个数据集各1000题上共享每题一次完整Dense Top-30召回与重排Top-5，分别形成Dense-Rerank5、DCS及等段落数Native-Matched条件，不启用EGR。各条件使用相同缓存Native排序与生成服务；与已保存上下文逐题一致时复用答案，否则仅生成缺失条件。该补充控制单独报告，不以独立Dense选择结果覆盖主模块表。'
 lines=[r'\begin{table}[H]',r'\centering',r'\scriptsize',r'\caption{三数据集共享稠密候选的来源控制。\\Candidate-source controls with shared dense selection on three datasets.}',r'\label{tab:dense-only-control}',r'\begin{adjustbox}{max width=\textwidth}',r'\begin{tabular}{lccccc|ccccc|ccccc}',r'\toprule',r' & \multicolumn{5}{c|}{HotpotQA} & \multicolumn{5}{c|}{2Wiki} & \multicolumn{5}{c}{MuSiQue} \\',r'\cmidrule(lr){2-6}\cmidrule(lr){7-11}\cmidrule(lr){12-16}',r'条件 & EM & F1 & E-R & FCR & Initial K & EM & F1 & E-R & FCR & Initial K & EM & F1 & E-R & FCR & Initial K \\',r'\midrule']
 for name,key in [('Dense-Rerank5','dense-rerank5'),('Native-Matched','native-matched'),('DCS','dcs')]:
  cells=[]
  for ds in DS:
   q=results[ds]['summary'][key];cells.extend([f'{100*q[k]:.1f}' for k in ['em','f1','e_r','fcr']]+[f"{q['k']:.2f}"])
  lines.append(name+' & '+' & '.join(cells)+r' \\')
 lines.extend([r'\bottomrule',r'\end{tabular}',r'\end{adjustbox}',r'\end{table}'])
 analyses=[]
 for ds,title in zip(DS,['HotpotQA','2Wiki','MuSiQue']):
  z=results[ds]['paired']['dcs-minus-dense-rerank5'];v=results[ds]['paired']['dcs-minus-native-matched']
  analyses.append(f"{title}中，DCS相对Dense-Rerank5的EM差值为{100*z['delta']:.1f}个百分点，95\\%置信区间为[{100*z['ci95'][0]:.1f},{100*z['ci95'][1]:.1f}]个百分点，胜/平/负为{z['wins']}/{z['ties']}/{z['losses']}；相对Native-Matched的差值为{100*v['delta']:.1f}个百分点，95\\%置信区间为[{100*v['ci95'][0]:.1f},{100*v['ci95'][1]:.1f}]个百分点。")
 analyses.append('这些差值刻画当前模型与封闭语料配置下的候选来源比较，须结合各自置信区间解释，不将点估计推广为普遍互补优势。Dense-only固定5段而DCS融合后段落数更多，因此二者差值不能全部归因于纯来源互补，也不表示等token预算下的优势；Native-Matched对照用于进一步区分候选来源与段落数量。')
 s=s[:intro_start]+intro+'\n'+'\n'.join(lines)+'\n'+ '\n'.join(analyses)+'\n\n'+s[nextsec:]
 P.write_text(s);(R/'three-dataset-publication-audit.json').write_text(json.dumps(proof,indent=2));print(json.dumps(proof,indent=2))

if __name__=='__main__':main()
