"""Targeted table refresh after all three in-place repairs pass; preserve table layout."""
import re
from pathlib import Path
from repair_p0_inplace import A, read

DS=['hotpotqa','two_wiki','musique']
P=Path('/home/kaibo/DCF-RAG/manuscript-zh.tex')

def main():
 for ds in DS: assert read(A/ds/'p0-final-audit.json')['status']=='complete'
 data=read(A/'tables.json');s=P.read_text()
 def values(z,keys):
  return ' & '.join('--' if z.get(k) is None else (f'{z[k]:.2f}' if k in ['initial_k','final_k'] else f'{100*z[k]:.1f}') for k in keys)
 def replace_row(label,name,cells):
  nonlocal s
  start=s.rfind(r'\begin{table}',0,s.index(r'\label{'+label+'}'));end=s.index(r'\end{table}',start)
  chunk=s[start:end];pattern=r'^'+re.escape(name)+r' & .*? \\\\(?=\n)'
  new,n=re.subn(pattern,lambda m:name+' & '+cells+r' \\',chunk,flags=re.M)
  if n==0 and name=='Native10': return  # Respect author removal, never reinsert rows.
  assert n==1,(label,name,n);s=s[:start]+new+s[end:]
 mainkeys=['em','token_f1','final_recall','final_fcr'];abkeys=mainkeys+['initial_k','final_k']
 for name,key in [('HippoRAG2','native5'),(r'\proposed{}','dense-egr')]:
  replace_row('tab:main',name,' & '.join(values(data[d][key],mainkeys) for d in DS))
 for name,key in [('Native5','native5'),('Native10','native10'),('Native-Matched','native-matched'),('DCS','dense'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  replace_row('tab:ablation',name,' & '.join(values(data[d][key],abkeys) for d in DS))
 for name,key in [('Native','native5'),('EGR','egr')]:replace_row('tab:egr-analysis',name,' & '.join(values(data[d][key],mainkeys) for d in DS))
 for ds,name in zip(DS,['HotpotQA','2Wiki','MuSiQue']):
  g=data[ds]['paired']['gate'];replace_row('tab:egr-analysis',name,f"{g['routed']} & {g['precision']:.3f} & {g['recall']:.3f} & {g['repair_rate']:.3f} & {g['harm']} & "+'/'.join(map(str,g['verifier'])))
 for name,key in [('EGR（默认$k=3,n+2$）','egr'),('全题整链','full-chain'),('EGR无补检索','egr-no-retrieval'),('桥接Top-$k=1$','k1'),('桥接Top-$k=5$','k5'),('预算$n+1$','b1'),('预算$n+3$','b3')]:
  replace_row('tab:control-sensitivity',name,' & '.join(values(data[d][key],mainkeys) for d in DS))
 for name,key in [('Native10','native10'),('Native-Matched','native-matched'),('Native5','native5'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  cells=[]
  for d in DS:
   u=data[d][key]['qa_usage'];cells.append(f"{u['completed']} & {u['prompt_tokens']/1000:.1f}k & {u['completion_tokens']/1000:.1f}k")
  replace_row('tab:cost',name,' & '.join(cells))
 P.write_text(s)
 print(P)

if __name__=='__main__':main()
