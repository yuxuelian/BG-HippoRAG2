"""Verify approved full results and copied prefix; publish distinct shared-Dense control."""
import hashlib,json,re
from pathlib import Path
from dense_control_formal import OWNER,read,item
P=Path('/home/kaibo/DCF-RAG/manuscript-zh.tex')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 full=OWNER/'full';m=read(full/'run-manifest.json');scores=read(full/'offline-metrics.json');audit=read(OWNER/'smoke-100/run-manifest.json')
 assert m['status']=='complete' and m['completed']==1000 and scores['n']==1000
 assert m['contract']==audit['contract']
 prefix=audit['requested_ids'] if 'requested_ids' in audit else [x['id'] for x in read(OWNER/'smoke-100/per-item-scores.json')]
 assert len(prefix)==len(set(prefix))==100
 for i in prefix:
  a=item(OWNER/'smoke-100',i);b=item(full,i)
  assert sha(a)==sha(b) and a.stat().st_ino!=b.stat().st_ino
 results=read(full/'per-item-scores.json');assert len(results)==len({x['id'] for x in results})==1000
 assert scores['failed']==scores['duplicate']==0
 assert scores['protocol']['shared_dense_selection'] and scores['protocol']['native_prefix_match'] and scores['protocol']['matched_k']
 s=P.read_text();assert r'\label{tab:dense-only-control}' not in s
 lines=[r'\begin{table}[H]',r'\centering',r'\small',r'\caption{HotpotQA共享稠密候选的来源控制。\\Candidate-source controls with shared dense selection on HotpotQA.}',r'\label{tab:dense-only-control}',r'\begin{tabular}{lccccc}',r'\toprule','条件 & EM & F1 & E-R & FCR & Initial K '+r'\\',r'\midrule']
 for name,key in [('Dense-Rerank5','dense-rerank5'),('Native-Matched','native-matched'),('DCS','dcs')]:
  z=scores['summary'][key];lines.append(name+' & '+' & '.join(f'{100*z[k]:.1f}' for k in ['em','f1','e_r','fcr'])+f" & {z['k']:.2f} "+r'\\')
 lines.extend([r'\bottomrule',r'\end{tabular}',r'\end{table}'])
 intro=r'表\ref{tab:dense-only-control}在HotpotQA的同一1000题上共享每题一次完整Dense Top-30召回与重排Top-5，分别形成Dense-Rerank5、DCS及等段落数Native-Matched条件。该补充控制不启用EGR，使用相同缓存Native排序与生成服务；与既有候选上下文逐题一致时复用已保存答案，否则仅生成缺失条件。Dense-only保留独立重排Top-5，DCS将其与Native Top-5稳定去重。由于独立Dense选择可能出现波动，该控制单独报告，不以新一轮共享候选结果覆盖主模块表。'
 z=scores['paired']['dcs-minus-dense-rerank5'];c=scores['paired']['dcs-minus-native-matched']
 analysis=(f"DCS相对Dense-Rerank5的EM差值为{100*z['delta']:.1f}个百分点，95\\%置信区间为[{100*z['ci95'][0]:.1f},{100*z['ci95'][1]:.1f}]个百分点，胜/平/负为{z['wins']}/{z['ties']}/{z['losses']}；相对Native-Matched的差值为{100*c['delta']:.1f}个百分点，95\\%置信区间为[{100*c['ci95'][0]:.1f},{100*c['ci95'][1]:.1f}]个百分点。")
 if z['ci95'][0]>0 and c['ci95'][0]>0:
  analysis+='该结果支持当前HotpotQA配置下融合候选优于单一路径及等数量原生候选的答案质量；Dense-only与DCS的段落数不同，因此不将差值全部解释为纯来源互补或等token优势，也不外推至另外两库。'
 else:
  analysis+='差值应结合区间解释，不能据点估计声称融合候选普遍优于Dense-only或等数量原生候选；该控制仅覆盖HotpotQA，且Dense-only与DCS的段落数不同，不证明跨数据集互补或等token优势。'
 block='\n'+intro+'\n'+'\n'.join(lines)+'\n'+analysis+'\n'
 marker=r'\subsection{EGR配对、Gate与最终校验器}';assert s.count(marker)==1;s=s.replace(marker,block+'\n'+marker)
 P.write_text(s)
 proof={'status':'pass','full_n':1000,'prefix_copied_hash_matches':100,'prefix_reruns':0,'dataset':'hotpotqa',
  'manifest_sha256':sha(full/'run-manifest.json'),'metrics_sha256':sha(full/'offline-metrics.json'),
  'separate_control_table':True,'main_results_preserved':True}
 (full/'publication-audit.json').write_text(json.dumps(proof,indent=2));print(json.dumps(proof,indent=2))

if __name__=='__main__':main()
