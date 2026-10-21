"""Evidence-driven MuSiQue table backfill; preserve all other dataset cells."""
import json,re,statistics
from pathlib import Path
from score_generic import em,md5
R=Path('experiment2/experiment_results/dense-egr');root=R/'musique-deepseek-full1000-v1'
p=Path('/home/kaibo/DCF-RAG/manuscript-zh-experiment2.tex');text=p.read_text();backup=p.parent/'review/musique-full1000';backup.mkdir(parents=True,exist_ok=True)
if not (backup/'before.tex').exists():(backup/'before.tex').write_text(text)
summ=json.loads((root/'all-condition-summary.json').read_text());gold={g['id']:g for g in map(json.loads,Path('experiment2/shared/00_1000_query/musique.official_gold_evidence.jsonl').read_text().splitlines())};cov=json.loads((R/'coverage/musique-deepseek-full1000-v1/musique-native10.json').read_text());rec=[];full=[]
for i,c in cov.items():
 e={md5(v['title'],v['text']) for v in gold[i]['gold_evidence']['evidence']};rec.append(len(e&set(c))/len(e));full.append(e<=set(c))
ns={'final_recall':statistics.mean(rec),'final_fcr':statistics.mean(full)}
def vals(s):return [f'{100*s[k]:.1f}' if k else '--' for k in ['em','token_f1',None,'final_recall','final_fcr']]
paired=json.loads((root/'frozen-scores.json').read_text());rows=[json.loads(f.read_text()) for f in (root/'frozen-egr/items').glob('*.json')];tp=fp=changed=fixed=broken=0;rr=[];ff=[]
for x in rows:
 g=gold[x['id']];b=em(x['baseline_answer'],g['answers']);tp+=x['routed'] and not b;fp+=x['routed'] and b;e={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']};rr.append(len(e&set(x['context_ids']))/len(e));ff.append(e<=set(x['context_ids']))
 for ev in x.get('egr',{}).get('egr',{}).get('events',[]):
  if ev.get('kind')=='answer_consistency_check':
   a,z=ev['before'],ev['after'];changed+=a!=z;fixed+=not em(a,g['answers']) and em(z,g['answers']);broken+=em(a,g['answers']) and not em(z,g['answers'])
ps={'em':paired['all']['egr_em'],'token_f1':paired['all']['egr_f1'],'final_recall':statistics.mean(rr),'final_fcr':statistics.mean(ff)}
mapname={'Native5':'native5','Native':'native5','DCS':'dense','EGR':'egr',r'\proposed{}':'dense-egr'}
for label in ['tab:main','tab:ablation','tab:egr-analysis','tab:control-sensitivity','tab:cost']:
 start=text.index('\\label{'+label+'}');end=text.index('\\end{table}',start);block=text[start:end];lines=block.splitlines();condition=None
 for n,line in enumerate(lines):
  if label in ['tab:main','tab:control-sensitivity']:
   if line and not line.startswith('&') and line in [r'\proposed{}','Native5','全题整链','EGR无补检索','EGR','桥接Top-$k=1$','桥接Top-$k=3$','桥接Top-$k=5$','预算$n+1$','预算$n+2$','预算$n+3$']:condition=line
   if line.startswith('&') and line.endswith('\\') and condition:
    # Last five cells on the MuSiQue line only (Hotpot/2Wiki lines have no row terminator).
    k={r'\proposed{}':'dense-egr','Native5':'native5','全题整链':'full-chain','EGR无补检索':'egr-no-retrieval','EGR':'egr','桥接Top-$k=1$':'k1','桥接Top-$k=3$':'egr','桥接Top-$k=5$':'k5','预算$n+1$':'b1','预算$n+2$':'egr','预算$n+3$':'b3'}[condition];lines[n]='& '+' & '.join(vals(summ[k]))+r' \\'
  elif line.startswith('MuSiQue &'):
   cells=[c.strip() for c in line.removesuffix('\\').split('&')];name=cells[1]
   if label=='tab:egr-analysis' and name not in mapname:
    wrong=1000-round(1000*paired['all']['baseline_em']);lines[n]='MuSiQue & '+f"{tp+fp} & {tp/(tp+fp):.3f} & {tp/wrong:.3f} & {paired['all']['wins']/wrong:.3f} & {paired['all']['losses']} & {changed}/{fixed}/{broken}"+r' \\';continue
   if name=='Native10':lines[n]='MuSiQue & Native10 & -- & -- & -- & '+f"{100*ns['final_recall']:.1f} & {100*ns['final_fcr']:.1f} & 10.00 & 10.00 & --"+r' \\';continue
   k=mapname[name];s=summ[k];run=R/'musique-deepseek-full1000-v1/musique'/k/'full';m=json.loads((run/'run-manifest.json').read_text());items=[json.loads(f.read_text()) for f in (run/'items').glob('*.json')];ik=statistics.mean(len(x['initial_context_ids']) for x in items);fk=statistics.mean(len(x['context_ids']) for x in items)
   if label=='tab:ablation':v=vals(s)+[f'{ik:.2f}',f'{fk:.2f}',str(m['qa_usage']['completed'])]
   elif label=='tab:egr-analysis':v=vals(ps if name=='EGR' else s)
   else:
    u=m['qa_usage'];v=[f'{fk:.2f}',str(u['completed']),f"{u['prompt_tokens']/1000:.1f}k",f"{u['completion_tokens']/1000:.1f}k",f"{sorted(x['elapsed_seconds'] for x in items)[949]:.1f}"]+vals(s)
   lines[n]='MuSiQue & '+name+' & '+' & '.join(v)+r' \\'
 text=text[:start]+'\n'.join(lines)+'\n'+text[end:]
text=text.replace('32.0','39.3').replace('and MuSiQue results use 100 questions each','results use 100 questions, while MuSiQue uses 1000 questions').replace('2Wiki与MuSiQue各为历史100题','MuSiQue为1000题，2Wiki为历史100题').replace('2Wiki与MuSiQue各条件均为历史100题','MuSiQue各条件为1000题，2Wiki各条件为历史100题').replace('2Wiki与MuSiQue按历史100题汇总','MuSiQue按1000题、2Wiki按历史100题汇总').replace('2Wiki与MuSiQue本地结果仍各为100题','MuSiQue本地结果已扩展到1000题，2Wiki仍为100题')
text+='\n% MuSiQue full1000 DeepSeek sources: musique-deepseek-full1000-v1/all-condition-summary.json and frozen-scores.json\n'
p.write_text(text)
(root/'paper-backfill-audit.json').write_text(json.dumps({'status':'tables_updated','paired':ps,'native10':ns,'gate':{'tp':tp,'fp':fp,'changed':changed,'fixed':fixed,'broken':broken}},indent=2))
print(p)
