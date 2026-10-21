"""Layout-only transformation: grouped dataset columns and two-row headers."""
from pathlib import Path
import re
P=Path('/home/kaibo/DCF-RAG/manuscript-zh-experiment2.tex')
DATASETS=['HotpotQA','2Wiki','MuSiQue']
def parse_rows(block):
 rows=[]
 for line in block.splitlines():
  if line.endswith(r'\\') and '&' in line:
   rows.append([v.strip() for v in line[:-2].split('&')])
 return rows

def panel(metrics,rows,title=None):
 k=len(metrics);out=[r'\begin{tabular}{l'+'|'.join(['c'*k]*3)+'}',r'\toprule']
 if title:out.append(r'\multicolumn{'+str(1+3*k)+r'}{c}{'+title+r'} \\');out.append(r'\midrule')
 out.append(' & '+' & '.join(r'\multicolumn{'+str(k)+'}{c'+('|' if i<2 else '')+'}{'+d+'}' for i,d in enumerate(DATASETS))+r' \\')
 out.append(''.join(r'\cmidrule(lr){'+str(2+i*k)+'-'+str(1+(i+1)*k)+'}' for i in range(3)))
 out.append('条件 & '+' & '.join(metrics*3)+r' \\');out.append(r'\midrule')
 out.extend(' & '.join(row)+r' \\' for row in rows);out.extend([r'\bottomrule',r'\end{tabular}']);return '\n'.join(out)

def transform(s):
 for label in ['tab:main','tab:ablation','tab:egr-analysis','tab:control-sensitivity','tab:cost']:
  pos=s.index(r'\label{'+label+'}');start=s.index(r'\begin{adjustbox}',pos);end=s.index(r'\end{adjustbox}',start)+len(r'\end{adjustbox}');block=s[start:end];rows=parse_rows(block)
  if label in ('tab:main','tab:control-sensitivity'):
   data=[r for r in rows if len(r)==16 and r[0] not in ('方法','设置','条件')];body=panel(['EM','F1','SF1','E-R','FCR'],data)
  else:
   grouped={d:{} for d in DATASETS}
   for r in rows:
    if r[0] in DATASETS:grouped[r[0]][r[1]]=r[2:]
   if label=='tab:ablation':
    cond=['Native5','Native10','DCS','EGR',r'\proposed{}'];data=[[c]+sum([grouped[d][c] for d in DATASETS],[]) for c in cond]
    quality=[[row[0]]+sum([row[1+i*8:1+i*8+5] for i in range(3)],[]) for row in data]
    costs=[[row[0]]+sum([row[1+i*8+5:1+(i+1)*8] for i in range(3)],[]) for row in data]
    body=panel(['EM','F1','SF1','E-R','FCR'],quality,'A. 效果指标')+'\n\\par\\medskip\n'+panel(['Initial K','Final K','QA调用'],costs,'B. 证据规模与调用成本')
   elif label=='tab:cost':
    cond=['Native5','EGR',r'\proposed{}'];data=[[c]+sum([grouped[d][c][:5] for d in DATASETS],[]) for c in cond];quality=[[c]+sum([grouped[d][c][5:] for d in DATASETS],[]) for c in cond]
    body=panel(['Final K','QA调用','输入token','输出token','P95/s'],data,'A. 生成成本与耗时')+'\n\\par\\medskip\n'+panel(['EM','F1','SF1','E-R','FCR'],quality,'B. 对应效果指标')
   else:
    data=[[c]+sum([grouped[d][c] for d in DATASETS],[]) for c in ['Native','EGR']]
    gates=[]
    for d in DATASETS:
     r=next(r for r in rows if r[0]==d and r[1] not in ('Native','EGR'));gates+=r[1:]
    gate_panel='\n'.join([r'\begin{tabular}{lcccccc}',r'\toprule',r'\multicolumn{7}{c}{B. Gate与最终校验器} \\',r'\midrule',r'数据集 & 接管数 & Gate P & Gate R & 错题修复率 & 正确$\rightarrow$错误 & 校验器改答/改对/改错 \\',r'\midrule',*[' & '.join([d]+gates[i*6:(i+1)*6])+r' \\' for i,d in enumerate(DATASETS)],r'\bottomrule',r'\end{tabular}'])
    body=panel(['EM','F1','SF1','E-R','FCR'],data,'A. 冻结初始证据配对')+'\n\\par\\medskip\n'+gate_panel
  body=body.replace('\\par\\medskip',r'\end{adjustbox}\par\medskip\begin{adjustbox}{max width=\textwidth}')
  s=s[:start]+r'\begin{adjustbox}{max width=\textwidth}'+'\n'+body+'\n'+r'\end{adjustbox}'+s[end:]
 return s
if __name__=='__main__':
 s=P.read_text();backup=P.parent/'review/sealed-full1000/before-grouped-headers.tex';backup.write_text(s);P.write_text(transform(s));print(P)
