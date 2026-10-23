"""Independent publication artifact checks (no models)."""
import hashlib,json,re
from pathlib import Path
from common import ROOT
from audit_replication import DS

A=ROOT/'experiment2/sealed/full1000-three-datasets-v1'
P=Path('/home/kaibo/DCF-RAG/manuscript-zh-experiment2.tex')

def main():
 s=P.read_text();d=json.loads((A/'tables.json').read_text())
 def table(label):
  pos=s.index('\\label{'+label+'}');return s[s.rfind('\\begin{table}',0,pos):s.index('\\end{table}',pos)]
 def cells(label,name):
  match=re.search(r'(?m)^'+re.escape(name)+r'\s*&([^\n]*)',table(label));assert match,(label,name)
  return [c.strip().removesuffix('\\\\').strip() for c in match[1].split('&')]
 def metrics(key):return [f'{100*d[ds][key][k]:.1f}' for ds in DS for k in ('em','token_f1','final_recall','final_fcr')]
 for n,k in [('HippoRAG2','native5'),(r'\proposed{}','dense-egr')]:assert cells('tab:main',n)==metrics(k)
 for n,k in [('Native5','native5'),('Native-Matched','native-matched'),('DCS','dense'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  expected=[v for ds in DS for v in [f'{100*d[ds][k][f]:.1f}' for f in ('em','token_f1','final_recall','final_fcr')]+[f'{d[ds][k][f]:.2f}' for f in ('initial_k','final_k')]]
  assert cells('tab:ablation',n)==expected,(n,cells('tab:ablation',n),expected)
 for n,k in [('Native','native5'),('EGR','paired')]:assert cells('tab:egr-analysis',n)==metrics(k)
 for n,k in [('EGR（默认$k=3,n+2$）','egr'),('全题整链','full-chain'),('EGR无补检索','egr-no-retrieval'),('EGR无最终校验（配对）','no-verifier'),('桥接Top-$k=1$','k1'),('桥接Top-$k=5$','k5'),('预算$n+1$','b1'),('预算$n+3$','b3')]:assert cells('tab:control-sensitivity',n)==metrics(k)
 for n,k in [('Dense-Rerank5','dense-rerank5'),('Native-Matched','native-matched'),('DCS','dense')]:
  expected=[c for ds in DS for c in [f'{100*d[ds]["dense-source-control"][k][f]:.1f}' for f in ('em','token_f1','final_recall','final_fcr')]+[f'{d[ds]["dense-source-control"][k]["initial_k"]:.2f}']]
  assert cells('tab:dense-only-control',n)==expected
 for n,k in [('Native-Matched','native-matched'),('Native5','native5'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  expected=[c for ds in DS for c in [str(d[ds][k]['qa_usage']['completed']),f"{d[ds][k]['qa_usage']['prompt_tokens']/1000:.1f}k",f"{d[ds][k]['qa_usage']['completion_tokens']/1000:.1f}k"]]
  assert cells('tab:cost',n)==expected
 prior=P.parent/'review/experiment2-seed42/refill-audit.json';provenance=json.loads(prior.read_text())
 for n,line in provenance['preserved_external_rows'].items():assert re.search(r'(?m)^'+n+r'\s*&[^\n]*',s)[0]==line
 original=P.with_name('manuscript-zh.tex');assert hashlib.sha256(original.read_bytes()).hexdigest()==provenance['original_manuscript_sha256']
 labels=re.findall(r'\\label\{([^}]+)\}',s);refs=re.findall(r'\\(?:ref|eqref)\{([^}]+)\}',s)
 assert len(labels)==len(set(labels));assert not set(refs)-set(labels),set(refs)-set(labels)
 for stale in ('9809','6313','11753','EM由54.4','62.8\\%','63.3\\%','64.4\\%','40.4\\%','历史DeepSeek分解','两表的EM、F1及检索指标相同'):
  assert stale not in s,stale
 print('PASS table metrics, all control columns, preserved Cat/Prop rows, original paper unchanged, labels/refs and stale-value checks')

if __name__=='__main__':main()
