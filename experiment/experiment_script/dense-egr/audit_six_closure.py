"""Independent artifact-to-manuscript audit for the six requested closure items."""
import hashlib,json,re,statistics
from pathlib import Path
from score_generic import em,f1,md5
ROOT=Path(__file__).resolve().parents[3];A=ROOT/'experiment/sealed/full1000-three-datasets-v1'
R=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022';P=ROOT.parent/'manuscript-zh.tex'

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def row(s,label,name):
 a=s.rfind(r'\begin{table}',0,s.index(r'\label{'+label+'}'));b=s.index(r'\end{table}',a)
 m=re.search(r'^'+re.escape(name)+r' & (.*?) \\\\(?=\n)',s[a:b],re.M);assert m,(label,name)
 return m[1].split(' & ')

def main():
 s=P.read_text();proof={};dense_cells={k:[] for k in ['dense-rerank5','dcs','native-matched']};before_cells=[];total_new=0
 for ds in ['hotpotqa','two_wiki','musique']:
  root=R/'dense-control' if ds=='hotpotqa' else R/'dense-control'/ds
  m=read(root/'full/run-manifest.json');z=read(root/'full/offline-metrics.json');assert m['status']=='complete' and m['completed']==1000
  gold={g['id']:g for g in map(json.loads,(A/ds/'gold-evaluation-only.jsonl').read_text().splitlines())}
  rs=[read(p) for p in (root/'full/items').glob('*.json')];assert len(rs)==len({x['id'] for x in rs})==1000 and {x['id'] for x in rs}==set(gold)
  for k in dense_cells:
   vals={key:[] for key in ['em','f1','e_r','fcr','k']}
   for x in rs:
    v=x['variants'][k];g=gold[x['id']];expected={md5(t['title'],t['text']) for t in g['gold_evidence']['evidence']};ids=v['context_ids']
    for key,value in [('em',em(v['answer'],g['answers'])),('f1',f1(v['answer'],g['answers'])),('e_r',len(expected&set(ids))/len(expected)),('fcr',int(expected<=set(ids))),('k',len(ids))]:vals[key].append(value)
   calc={key:statistics.mean(v) for key,v in vals.items()}
   for key in calc:assert abs(calc[key]-z['summary'][k][key])<1e-12,(ds,k,key)
   dense_cells[k].extend([f'{100*calc[key]:.1f}' for key in ['em','f1','e_r','fcr']]+[f"{calc['k']:.2f}"])
  prior=read(root/'smoke-100/per-item-scores.json');assert len(prior)==100
  for x in prior:
   name=hashlib.sha256(x['id'].encode()).hexdigest()+'.json';a=root/'smoke-100/items'/name;b=root/'full/items'/name
   assert sha(a)==sha(b) and a.stat().st_ino!=b.stat().st_ino
  approval=R/'dense-full-approval.json' if ds=='hotpotqa' else R/(ds+'-dense-full-approval.json')
  ap=read(approval);assert ap['approved'] and ap['dataset']==ds and ap['audit_sha256']==sha(root/'smoke-100/run-manifest.json')
  total_new+=z['resources']['new_qa_calls']
  vp=R/'verifier-prefix-full'/ds;v=read(vp/'summary.json');items=[json.loads(l) for l in (vp/'items.jsonl').read_text().splitlines()]
  assert len(items)==len({x['id'] for x in items})==1000 and {x['id'] for x in items}==set(gold)
  for x in items:
   g=gold[x['id']];assert em(x['before'],g['answers'])==x['before_em'] and em(x['after'],g['answers'])==x['after_em']
   assert abs(f1(x['before'],g['answers'])-x['before_f1'])<1e-12
  assert abs(statistics.mean(x['before_em'] for x in items)-v['before_em'])<1e-12
  assert abs(statistics.mean(x['after_em'] for x in items)-v['after_em'])<1e-12
  base=read(A/'tables.json')[ds]['egr'];before_cells.extend([f"{100*v['before_em']:.1f}",f"{100*v['before_f1']:.1f}",f"{100*base['final_recall']:.1f}",f"{100*base['final_fcr']:.1f}"])
  proof[ds]={'dense_full_n':1000,'dense_means_independently_recomputed':True,'prefix_hashes':100,'prefix_reruns':0,'full_approved_after_matching_audit':True,'verifier_pair_n':1000,'new_qa':z['resources']['new_qa_calls']}
 for name,key in [('Dense-Rerank5','dense-rerank5'),('DCS','dcs'),('Native-Matched','native-matched')]:assert row(s,'tab:dense-only-control',name)==dense_cells[key]
 assert row(s,'tab:control-sensitivity','EGR无最终校验（配对）')==before_cells
 assert all(t in s for t in [r'\section{结论}','Abstract','Keywords:','native HippoRAG2 Top-5 baseline','最强基线','[1.2,5.8]','[7.3,11.8]','[7.2,12.9]'])
 labels=re.findall(r'\\label\{([^}]+)\}',s);assert len(labels)==len(set(labels));assert not set(re.findall(r'\\(?:ref|eqref)\{([^}]+)\}',s))-set(labels)
 stack=[]
 for m in re.finditer(r'\\(begin|end)\{([^}]+)\}',s):
  if m[1]=='begin':stack.append(m[2])
  else:assert stack.pop()==m[2]
 assert not stack
 bib=ROOT.parent/'references.bib';keys=set(re.findall(r'@\w+\{([^,]+)',bib.read_text()));assert all(k.strip() in keys for c in re.findall(r'\\cite\{([^}]+)\}',s) for k in c.split(','))
 params=ROOT.parent/'review/参数预设与决策来源档案-2026年10月23日.md';assert params.exists() and '不是伪装成实验前' in params.read_text()
 proof.update(status='pass',manuscript_sha256=sha(P),parameter_archive_sha256=sha(params),total_dense_new_qa=total_new,
   checks='3000 Dense and 3000 verifier pairs independently scored; table cells, approvals, copied prefixes, conclusion, English metadata, baseline CIs, parameter archive, labels/cites/environments',
   compilation='not requested; source checks only')
 (R/'six-item-final-audit.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2));print(json.dumps(proof,indent=2))

if __name__=='__main__':main()
