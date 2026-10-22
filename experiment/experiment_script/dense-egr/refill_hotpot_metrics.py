"""Recollect HotpotQA only, verify metrics, replace numeric cells/tokens only."""
import json,re,hashlib
from pathlib import Path
from repair_p0_inplace import A,read,rows,atomic
from finalize_p0_inplace import metrics,bootstrap,usage
P=Path('/home/kaibo/DCF-RAG/manuscript-zh.tex')

def main():
 root=A/'hotpotqa';assert read(root/'p0-final-audit.json')['status']=='complete'
 gold={x['id']:x for x in map(json.loads,(root/'gold-evaluation-only.jsonl').read_text().splitlines())};data={};rr={}
 arms=['native5','dense','egr','dense-egr','full-chain','egr-no-retrieval','k1','k5','b1','b3','native10','native-matched']
 for a in arms:
  path=root/'runs'/a/'items' if a not in ['native10','native-matched'] else A/'native-controls-v2/hotpotqa/full'/a/'items'
  rr[a]=rows(path);z,_=metrics(rr[a],gold);us=[usage(x) for _,x in rr[a].values()]
  z['qa_usage']={k:sum(u[k] for u in us) for k in ['completed','prompt_tokens','completion_tokens']};z['p95']=None;data[a]=z
  saved=read(A/'tables.json')['hotpotqa'][a]
  for k in ['em','token_f1','final_recall','final_fcr','initial_k','final_k']:assert abs(z[k]-saved[k])<1e-12,(a,k)
 data['dcs_vs_matched']=bootstrap(rr['native-matched'],rr['dense'],gold);data['paired']=read(root/'frozen-scores.json');data['full_vs_egr']=bootstrap(rr['egr'],rr['dense-egr'],gold)
 atomic(root/'p0-hotpot-recollected-metrics.json',data)
 s=P.read_text();before=s;backup=root/'p0-manuscript-before-hotpot-only.tex'
 if not backup.exists():backup.write_text(before)
 def row(label,name,values,whole=False):
  nonlocal s
  start=s.rfind(r'\begin{table}',0,s.index(r'\label{'+label+'}'));end=s.index(r'\end{table}',start);chunk=s[start:end]
  pattern=r'^'+re.escape(name)+r' & (.*?) \\\\(?=\n)'
  def change(m):
   cells=m[1].split(' & ');assert len(cells)>=len(values);cells[:len(values)]=values
   return name+' & '+' & '.join(cells)+r' \\'
  chunk,n=re.subn(pattern,change,chunk,flags=re.M);assert n==1,(label,name);s=s[:start]+chunk+s[end:]
 def vals(arm,ks):return [f'{data[arm][k]:.2f}' if k.endswith('_k') else f'{100*data[arm][k]:.1f}' for k in ks]
 keys=['em','token_f1','final_recall','final_fcr']
 for name,a in [('HippoRAG2','native5'),(r'\proposed{}','dense-egr')]:row('tab:main',name,vals(a,keys))
 for name,a in [('Native5','native5'),('Native10','native10'),('Native-Matched','native-matched'),('DCS','dense'),('EGR','egr'),(r'\proposed{}','dense-egr')]:row('tab:ablation',name,vals(a,keys+['initial_k','final_k']))
 for name,a in [('Native','native5'),('EGR','egr')]:row('tab:egr-analysis',name,vals(a,keys))
 g=data['paired']['gate'];row('tab:egr-analysis','HotpotQA',[str(g['routed']),f"{g['precision']:.3f}",f"{g['recall']:.3f}",f"{g['repair_rate']:.3f}",str(g['harm']),'/'.join(map(str,g['verifier']))])
 for name,a in [('EGR（默认$k=3,n+2$）','egr'),('全题整链','full-chain'),('EGR无补检索','egr-no-retrieval'),('桥接Top-$k=1$','k1'),('桥接Top-$k=5$','k5'),('预算$n+1$','b1'),('预算$n+3$','b3')]:row('tab:control-sensitivity',name,vals(a,keys))
 for name,a in [('Native10','native10'),('Native-Matched','native-matched'),('Native5','native5'),('EGR','egr'),(r'\proposed{}','dense-egr')]:
  u=data[a]['qa_usage'];row('tab:cost',name,[str(u['completed']),f"{u['prompt_tokens']/1000:.1f}k",f"{u['completion_tokens']/1000:.1f}k",'--'])
 changes=[('EM reached 62.8,','EM reached 63.3,'),('by 8.4, 9.8','by 8.9, 9.8'),('62.8\\%、64.7','63.3\\%、64.7'),('提高8.4、9.8','提高8.9、9.8'),('FCR分别为94.0\\%、','FCR分别为94.2\\%、'),('Initial K为7.038、','Initial K为7.050、'),('完整方法为7.062、','完整方法为7.050、'),('分别为75、4、94','分别为0、4、94'),('题数为62、1、75','题数为0、1、75'),('分别为56.0\\%、55.5','分别为56.1\\%、55.5'),('分别为3.2、2.0和0.8','分别为3.5、2.0和0.8'),('[1.6,4.9]','[2.0,5.1]'),('52/928/20','51/933/16'),('[5.0,8.0]','[5.0,8.1]'),('EM相差3.2、4.0','EM相差3.4、4.0'),('题数为47、0、74','题数为0、0、74'),('题数为33、0、63','题数为0、0、63'),('89.2/79.7与89.0/79.4','89.2/79.6与89.2/79.6')]
 for old,new in changes:
  assert old in s,old;s=s.replace(old,new)
 # Numeric-only source change invariant, including replaced P95 -> --.
 def erase_numbers(t):
  t=re.sub(r'(?<![A-Za-z])\d+(?:\.\d+)?','',t)
  return t.replace('--','')
 assert erase_numbers(s)==erase_numbers(before),'non-numeric prose changed'
 # Check all non-Hotpot table cells stayed byte-identical.
 oldtabs=re.findall(r'\\begin\{tabular\}.*?\\end\{tabular\}',before,re.S);newtabs=re.findall(r'\\begin\{tabular\}.*?\\end\{tabular\}',s,re.S)
 for old,new in zip(oldtabs,newtabs):
  for ol,nl in zip(old.splitlines(),new.splitlines()):
   if ol==nl:continue
   oc,nc=ol.split(' & '),nl.split(' & ')
   if ol.startswith('HotpotQA &'):continue
   k=6 if len(oc)==19 else 4
   assert oc[k+1:]==nc[k+1:],(ol,nl)
 P.write_text(s)
 atomic(root/'p0-hotpot-manuscript-refill-audit.json',{'status':'pass','metric_source':'fresh offline recollection of 12x1000 records',
  'numeric_only':True,'other_dataset_cells_unchanged':True,'before_sha256':hashlib.sha256(before.encode()).hexdigest(),
  'after_sha256':hashlib.sha256(s.encode()).hexdigest(),'p95':'unavailable; -- rather than mixed latency'})
 print('HotpotQA numeric-only refill verified',P)

if __name__=='__main__':main()
