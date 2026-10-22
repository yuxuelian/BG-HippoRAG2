"""Assert every visible repaired dataset cell and key derived claims matches final metrics."""
import re,json
from pathlib import Path
from repair_p0_inplace import A,read,atomic
P=Path('/home/kaibo/DCF-RAG/manuscript-zh.tex');DS=['hotpotqa','two_wiki','musique']

def main():
 s=P.read_text();d=read(A/'tables.json');checks=0
 def row(label,name):
  a=s.rfind(r'\begin{table}',0,s.index(r'\label{'+label+'}'));b=s.index(r'\end{table}',a)
  m=re.search(r'^'+re.escape(name)+r' & (.*?) \\\\(?=\n)',s[a:b],re.M);assert m,(label,name)
  return m[1].split(' & ')
 def expected(arm,keys):return [f'{d[ds][arm][k]:.2f}' if k in ['initial_k','final_k'] else f'{100*d[ds][arm][k]:.1f}' for ds in DS for k in keys]
 keys=['em','token_f1','final_recall','final_fcr']
 mapping={'tab:main':[('HippoRAG2','native5'),(r'\proposed{}','dense-egr')],
  'tab:ablation':[('Native5','native5'),('Native-Matched','native-matched'),('DCS','dense'),('EGR','egr'),(r'\proposed{}','dense-egr')],
  'tab:egr-analysis':[('Native','native5'),('EGR','egr')],
  'tab:control-sensitivity':[('EGR（默认$k=3,n+2$）','egr'),('全题整链','full-chain'),('EGR无补检索','egr-no-retrieval'),('桥接Top-$k=1$','k1'),('桥接Top-$k=5$','k5'),('预算$n+1$','b1'),('预算$n+3$','b3')]}
 for label,pairs in mapping.items():
  for name,arm in pairs:
   vals=expected(arm,keys+(['initial_k','final_k'] if label=='tab:ablation' else []))
   assert row(label,name)==vals,(label,name);checks+=len(vals)
 for name,arm in [('Native-Matched','native-matched'),('Native5','native5'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  vals=[]
  for ds in DS:
   u=d[ds][arm]['qa_usage'];vals.extend([str(u['completed']),f"{u['prompt_tokens']/1000:.1f}k",f"{u['completion_tokens']/1000:.1f}k"])
  assert row('tab:cost',name)==vals;checks+=len(vals)
 for ds,name in zip(DS,['HotpotQA','2Wiki','MuSiQue']):
  g=d[ds]['paired']['gate'];v=[str(g['routed']),f"{g['precision']:.3f}",f"{g['recall']:.3f}",f"{g['repair_rate']:.3f}",str(g['harm']),'/'.join(map(str,g['verifier']))]
  assert row('tab:egr-analysis',name)==v;checks+=len(v)
 assert all(abs(100*(d[ds]['dense-egr']['em']-d[ds]['native5']['em'])-v)<1e-10 for ds,v in zip(DS,[8.9,9.5,13.7]))
 assert '63.3\\%、64.4\\%和40.4\\%' in s
 for stale in ['尚未通过同等起点核验','当前表内控制结果尚未','仍有63题初始证据','平均初始上下文数为7.60']:
  assert stale not in s,stale
 labels=re.findall(r'\\label\{([^}]+)\}',s);assert len(labels)==len(set(labels));assert not set(re.findall(r'\\(?:ref|eqref)\{([^}]+)\}',s))-set(labels)
 stack=[]
 for m in re.finditer(r'\\(begin|end)\{([^}]+)\}',s):
  if m[1]=='begin':stack.append(m[2])
  else:assert stack.pop()==m[2]
 assert not stack
 atomic(A/'p0-manuscript-final-audit.json',{'status':'pass','dataset_numeric_cells_checked':checks,'derived_main_gains':[8.9,9.5,13.7],
  'references_and_environments':'pass','stale_inconsistency_statements':'absent','build':'source checks only; no PDF requested'})
 print('PASS',checks,'dataset cells, gains, references, environments and stale claims')

if __name__=='__main__':main()
