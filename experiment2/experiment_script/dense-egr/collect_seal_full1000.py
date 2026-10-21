"""Move complete 1000-question experiment artifacts into an auditable archive."""
import json,hashlib,shutil,os,statistics
from pathlib import Path
from score_generic import em,md5
O=Path('experiment2/experiment_results/dense-egr');A=Path('experiment2/sealed/full1000-three-datasets-v1');assert not A.exists();A.mkdir(parents=True)
all_data={};moves=[]
for ds,name in [('hotpotqa','full1000-fresh-v1'),('musique','musique-deepseek-full1000-v1'),('two_wiki','two_wiki-deepseek-full1000-v1')]:
 dest=A/ds;dest.mkdir();root=O/name
 gold={g['id']:g for g in map(json.loads,Path(f'experiment2/shared/00_1000_query/{ds}.official_gold_evidence.jsonl').read_text().splitlines())};data={}
 for label,run,arm in [(a,name,a) for a in ['native5','dense','egr','dense-egr','full-chain','egr-no-retrieval']]+[(v,('full1000-fresh-'+v+'-v1' if ds=='hotpotqa' else f'{ds}-deepseek-full1000-{v}-v1'),'egr') for v in ['k1','k5','b1','b3']]:
  p=O/run/ds/arm/'full';m=json.loads((p/'run-manifest.json').read_text());rows=[json.loads(f.read_text()) for f in (p/'items').glob('*.json')];assert m['status']=='complete' and len(rows)==m['completed']==1000 and len({x['id'] for x in rows})==1000
  scores=[]
  for x in rows:
   g=gold[x['id']];e={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']};scores.append((em(x['answer'],g['answers']),__import__('score_generic').f1(x['answer'],g['answers']),len(e&set(x['context_ids']))/len(e),e<=set(x['context_ids'])))
  s=dict(zip(['em','token_f1','final_recall','final_fcr'],map(statistics.mean,zip(*scores))));s.update(sf1=None,initial_k=statistics.mean(len(x['initial_context_ids']) for x in rows),final_k=statistics.mean(len(x['context_ids']) for x in rows),qa_usage=m['qa_usage'],p95=sorted(x['elapsed_seconds'] for x in rows)[949]);data[label]=s
  target=dest/'runs'/label;target.parent.mkdir(exist_ok=True);shutil.move(str(p),target);moves.append({'source':str(p.resolve()),'destination':str(target.resolve())})
  scored=O/'scored'/run/ds/arm
  if scored.exists():shutil.move(str(scored),dest/('scored-'+label))
 for rel in ['frozen-egr','frozen-snapshot','frozen-scores.json','prepared','approval.json','final-audit.json','input-replacement-audit.json']:
  p=root/rel
  if p.exists():shutil.move(str(p),dest/p.name)
 cov=O/'coverage'/name/(ds+'-native10.json');shutil.move(str(cov),dest/'native10.json');c=json.loads((dest/'native10.json').read_text());cr=[];cf=[]
 for i,ids in c.items():
  e={md5(v['title'],v['text']) for v in gold[i]['gold_evidence']['evidence']};cr.append(len(e&set(ids))/len(e));cf.append(e<=set(ids))
 data['native10']={'final_recall':statistics.mean(cr),'final_fcr':statistics.mean(cf)}
 paired=json.loads((dest/'frozen-scores.json').read_text());pr=[json.loads(p.read_text()) for p in (dest/'frozen-egr/items').glob('*.json')];tp=fp=ch=fx=br=0;er=[];fc=[]
 for x in pr:
  g=gold[x['id']];b=em(x['baseline_answer'],g['answers']);tp+=x['routed'] and not b;fp+=x['routed'] and b;e={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']};er.append(len(e&set(x['context_ids']))/len(e));fc.append(e<=set(x['context_ids']))
  for ev in x.get('egr',{}).get('egr',{}).get('events',[]):
   if ev.get('kind')=='answer_consistency_check':
    a,z=ev['before'],ev['after'];ch+=a!=z;fx+=not em(a,g['answers']) and em(z,g['answers']);br+=em(a,g['answers']) and not em(z,g['answers'])
 wrong=1000-round(1000*paired['all']['baseline_em']);paired.update(final_recall=statistics.mean(er),final_fcr=statistics.mean(fc),gate={'routed':tp+fp,'precision':tp/(tp+fp),'recall':tp/wrong,'repair_rate':paired['all']['wins']/wrong,'harm':paired['all']['losses'],'verifier':[ch,fx,br]});data['paired']=paired
 shutil.copy2(f'experiment2/shared/00_1000_query/{ds}.official_gold_evidence.jsonl',dest/'gold-evaluation-only.jsonl')
 manifests=O/'site-manifests'/name
 if manifests.exists():shutil.copytree(manifests,dest/'site-manifests')
 all_data[ds]=data
(A/'tables.json').write_text(json.dumps(all_data,ensure_ascii=False,indent=2));(A/'relocation.json').write_text(json.dumps(moves,indent=2));(A/'README.md').write_text('Complete 1000-question experiments. SF1 deferred. HotpotQA Qwen plans; MuSiQue/2Wiki historical DeepSeek plans. 2Wiki initial retrieval warm cache. Paths in original manifests are immutable historical provenance; relocation.json maps moved runs. No original files rewritten.\n')
files=[]
for p in sorted(A.rglob('*')):
 if p.is_file():
  assert not p.is_symlink();h=hashlib.sha256()
  with p.open('rb') as f:
   for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
  files.append({'path':str(p.relative_to(A)),'bytes':p.stat().st_size,'sha256':h.hexdigest()})
(A/'SEALED.json').write_text(json.dumps({'schema':'full1000-archive-v1','rule':'immutable; no writes in place','datasets':['hotpotqa','musique','two_wiki'],'files':files},indent=2))
for p in A.rglob('*'):p.chmod(0o555 if p.is_dir() else 0o444)
A.chmod(0o555);print(A.resolve(),len(files))
