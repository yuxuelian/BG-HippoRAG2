"""Update only revised MuSiQue main cells and all related numeric claims from actual outputs."""
import json,re,hashlib
from pathlib import Path
from adopt_one_complete_snapshot import W,D,B
from repair_p0_inplace import A,ROOT,read
from finalize_p0_inplace import bootstrap
from score_generic import em,f1
from review_closure_offline import ci
P=ROOT.parent/'manuscript-zh.tex';R=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022'

def main():
 data=read(A/'tables.json');old=read(W/'derived-original-backup/tables.json');ds='musique';z=data[ds];oz=old[ds]
 s=P.read_text();before=s;(W/'manuscript-before-single-snapshot.tex').write_text(s)
 def change(label,name,values,offset):
  nonlocal s
  a=s.rfind(r'\begin{table}',0,s.index(r'\label{'+label+'}'));b=s.index(r'\end{table}',a);chunk=s[a:b]
  pat=r'^'+re.escape(name)+r' & (.*?) \\\\(?=\n)'
  def fn(m):
   cells=m[1].split(' & ');cells[offset:offset+len(values)]=values;return name+' & '+' & '.join(cells)+r' \\'
  chunk,n=re.subn(pat,fn,chunk,flags=re.M);assert n==1;s=s[:a]+chunk+s[b:]
 def vals(k):return [f'{100*z[k][t]:.1f}' for t in ['em','token_f1','final_recall','final_fcr']]
 change('tab:main',r'\proposed{}',vals('dense-egr'),8)
 for name,k in [('Native-Matched','native-matched'),('DCS','dense'),(r'\proposed{}','dense-egr')]:change('tab:ablation',name,vals(k)+[f"{z[k]['initial_k']:.2f}",f"{z[k]['final_k']:.2f}"],12)
 for name,k in [('Native-Matched','native-matched'),(r'\proposed{}','dense-egr')]:
  u=z[k]['qa_usage'];change('tab:cost',name,[str(u['completed']),f"{u['prompt_tokens']/1000:.1f}k",f"{u['completion_tokens']/1000:.1f}k"],6)
 # All point-estimate claims must follow changed actual main metrics, not be forced to old values.
 changes={}
 for k in ['dense-egr']:
  for t in ['em','final_fcr']:
   ov,nv=f'{100*oz[k][t]:.1f}',f'{100*z[k][t]:.1f}'
   if ov!=nv:changes[ov+r'\%']=nv+r'\%';changes[ov+r'\%,']=nv+r'\%,'
 oldgain=f"{100*(oz['dense-egr']['em']-oz['native5']['em']):.1f}";newgain=f"{100*(z['dense-egr']['em']-z['native5']['em']):.1f}"
 if oldgain!=newgain:changes[oldgain+'个百分点']=newgain+'个百分点';changes[oldgain+' percentage']=newgain+' percentage'
 for a,b in changes.items():s=s.replace(a,b)
 # Two structured CI sentences in module analysis: recompute MuSiQue entries only.
 for key,oldcl,newcl in [('dcs_vs_matched','DCS相对Native-Matched','DCS相对Native-Matched'),('full_vs_egr','完整方法相对EGR','完整方法相对EGR')]:
  ov,nv=oz[key],z[key]
  # Replace exact MuSiQue CI and wins strings; unique where present.
  a=f"[{100*ov['delta_em_ci95'][0]:.1f},{100*ov['delta_em_ci95'][1]:.1f}]";b=f"[{100*nv['delta_em_ci95'][0]:.1f},{100*nv['delta_em_ci95'][1]:.1f}]"
  oldwins=f"{ov['wins']}/{ov['ties']}/{ov['losses']}";newwins=f"{nv['wins']}/{nv['ties']}/{nv['losses']}"
  for match in list(re.finditer(r'^.*'+re.escape(oldcl)+r'.*$',s,re.M))[::-1]:
   line=match[0].replace(a,b).replace(oldwins,newwins)
   olddelta=f"和{100*ov['delta_em']:.1f}个百分点";newdelta=f"和{100*nv['delta_em']:.1f}个百分点";line=line.replace(olddelta,newdelta)
   s=s[:match.start()]+line+s[match.end():]
 # K in narrative, not broad model/config numbers.
 s=s.replace('7.621','7.622')
 # Main vs Hippo and strongest baseline CIs: recompute and replace their complete existing paragraphs.
 gold={x['id']:x for x in map(json.loads,(A/ds/'gold-evaluation-only.jsonl').read_text().splitlines())}
 def rr(arm):return {x['id']:x for p in (A/ds/'runs'/arm/'items').glob('*.json') for x in [read(p)]}
 bg,native=rr('dense-egr'),rr('native5');ids=sorted(bg)
 prop={x['query_id']:x for x in map(json.loads,(ROOT.parent/'baseline/PropRAG/experiment/experiment_results/rerun-20261021/full/musique/per-query-offline-metrics.jsonl').read_text().splitlines())}
 fresh={name:ci([em(bg[i]['answer'],gold[i]['answers'])-(em(native[i]['answer'],gold[i]['answers']) if name=='HippoRAG2' else float(prop[i]['em'])) for i in ids]) for name in ['HippoRAG2','PropRAG']}
 (W/'recomputed-main-ci.json').write_text(json.dumps(fresh,indent=2))
 # Match paragraphs by semantic anchors; modify only old MuSiQue numeric segment.
 for anchor,key in [('相对HippoRAG2的EM差值','HippoRAG2'),('按主表非本文条件','PropRAG')]:
  m=next((m for m in re.finditer(r'^.*$',s,re.M) if anchor in m[0]),None);assert m,anchor
  line=m[0];q=fresh[key]
  if key=='HippoRAG2':
   line=line.replace('和'+oldgain+'个百分点','和'+newgain+'个百分点')
   line=line.replace('[11.1,16.3]',f"[{100*q['ci95'][0]:.1f},{100*q['ci95'][1]:.1f}]").replace('165/807/28',f"{q['wins']}/{q['ties']}/{q['losses']}")
  else:
   line=line.replace('和10.0个百分点',f"和{100*q['delta']:.1f}个百分点").replace('[7.2,12.9]',f"[{100*q['ci95'][0]:.1f},{100*q['ci95'][1]:.1f}]").replace('165/770/65',f"{q['wins']}/{q['ties']}/{q['losses']}")
  s=s[:m.start()]+line+s[m.end():]
 # English gains use comma lists and separate full-chain recall sentence.
 s=s.replace('and '+oldgain+' percentage points','and '+newgain+' percentage points')
 # Keep a clear one-item revision record; no claim of recovering missing historical Dense5.
 marker='该补充控制单独报告，不以独立Dense选择结果覆盖主模块表；'
 if marker in s:s=s.replace(marker,'其中MuSiQue一道题因原完整Dense Top-5未保存，经单次同配置召回与重排建立新的完整候选快照，并同步主实验和补充实验的对应分支；这是一项单题规范修订，不是对缺失历史选择的反推。该补充控制单独报告，不以其他独立Dense选择结果覆盖主模块表；')
 P.write_text(s);print('Updated revised main cells and claims',{'old_main':oz['dense-egr'],'new_main':z['dense-egr'],'fresh_ci':fresh})
if __name__=='__main__':main()
