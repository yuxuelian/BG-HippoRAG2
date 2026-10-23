"""Publish only corrected Matched cells and their paired CIs; audit every mutation."""
import copy,hashlib,json,re
from pathlib import Path
from repair_matched_reuse import ROOT,A,R,B,read,sha
P=ROOT.parent/'manuscript-zh.tex'

def main():
 report=read(R/'matched-reuse-correction-v1.json');proof={};newcells=[];replacements=[]
 for ds,title in [('hotpotqa','HotpotQA'),('two_wiki','2Wiki'),('musique','MuSiQue')]:
  root=R if ds=='hotpotqa' else R/ds;z=read(root/'full/offline-metrics.json')
  sources={x['id']:x for p in (A/'native-controls-v2'/ds/'full/native-matched/items').glob('*.json') for x in [read(p)]}
  same=diff=0
  for p in (root/'full/items').glob('*.json'):
   x=read(p);v=x['variants']['native-matched'];src=sources[x['id']]
   if v['context_ids']==src['context_ids']:
    same+=1;u=src['metadata'].get('native_metadata',src['metadata']);assert v['answer']==src['answer']
    assert all(v['usage'][k]==u[k] for k in ['prompt_tokens','completion_tokens'])
   else:diff+=1
   backup=B/p.relative_to(R)
   if backup.exists():
    old=read(backup);old['variants']['native-matched']=copy.deepcopy(v);assert old==x,'unexpected mutation outside Matched branch'
  stats=report['datasets'][ds]
  for item in stats['different_evidence_preserved']:assert sha(root/'full/items'/(hashlib.sha256(item['id'].encode()).hexdigest()+'.json'))==item['sha256']
  for item in stats['files']:assert sha(Path(item['backup']))==item['before_sha256'] and sha(Path(item['path']))==item['after_sha256']
  inp=read(A/ds/'p0-repair-input.json')['rows']
  for r in inp[:100]:
   name=hashlib.sha256(r['id'].encode()).hexdigest()+'.json';assert sha(root/'smoke-100/items'/name)==sha(root/'full/items'/name)
  expected={'hotpotqa':0,'two_wiki':10,'musique':2}[ds];assert len(stats['answer_changes'])==expected
  assert same+diff==1000
  proof[ds]={'same_evidence_canonical_answer_usage_matches':same,'different_evidence_unchanged':diff,'answer_changes':expected,'backup_hashes':'pass','non_matched_branches':'byte-equivalent parsed content','prefix_hashes':100}
  q=z['summary']['native-matched'];newcells.extend([f'{100*q[k]:.1f}' for k in ['em','f1','e_r','fcr']]+[f"{q['k']:.2f}"])
  old=read(B/(root/'full/offline-metrics.json').relative_to(R));a=old['paired']['dcs-minus-native-matched'];b=z['paired']['dcs-minus-native-matched']
  oldtext=f"相对Native-Matched的差值为{100*a['delta']:.1f}个百分点，95\\%置信区间为[{100*a['ci95'][0]:.1f},{100*a['ci95'][1]:.1f}]个百分点。"
  newtext=f"相对Native-Matched的差值为{100*b['delta']:.1f}个百分点，95\\%置信区间为[{100*b['ci95'][0]:.1f},{100*b['ci95'][1]:.1f}]个百分点。"
  replacements.append((title,oldtext,newtext))
 s=P.read_text();before=s;(R/'manuscript-before-matched-reuse.tex').write_text(before)
 a=s.rfind(r'\begin{table}',0,s.index(r'\label{tab:dense-only-control}'));b=s.index(r'\end{table}',a)
 chunk=s[a:b];pattern=r'^Native-Matched & .*? \\\\(?=\n)';chunk,n=re.subn(pattern,lambda m:'Native-Matched & '+' & '.join(newcells)+r' \\',chunk,flags=re.M);assert n==1;s=s[:a]+chunk+s[b:]
 for title,old,new in replacements:
  pattern=r'^'+title+r'中，DCS相对Dense-Rerank5.*$';m=re.search(pattern,s,re.M);assert m and old in m[0],title
  s=s[:m.start()]+m[0].replace(old,new)+s[m.end():]
 old='与已保存上下文逐题一致时复用答案，否则仅生成缺失条件。该补充控制单独报告，不以独立Dense选择结果覆盖主模块表。'
 new='与已保存上下文逐题一致时优先复用同名条件的规范答案及对应调用用量，否则仅生成缺失条件。该补充控制单独报告，不以独立Dense选择结果覆盖主模块表；新Dense选择导致候选确有差异的题保留独立运行身份，不强制其指标与主表相同。'
 assert s.count(old)==1;s=s.replace(old,new)
 # All other tables must remain byte-identical, including main metrics and costs.
 def tables(t):return re.findall(r'\\begin\{table\}.*?\\end\{table\}',t,re.S)
 oldtabs,newtabs=tables(before),tables(s);assert len(oldtabs)==len(newtabs)
 for x,y in zip(oldtabs,newtabs):
  if r'\label{tab:dense-only-control}' not in x:assert x==y
 P.write_text(s);report.update(status='complete',model_calls=0,verification=proof,manuscript_sha256=sha(P));(R/'matched-reuse-correction-v1.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
 print(json.dumps(proof,indent=2));print('Matched row',newcells)

if __name__=='__main__':main()
