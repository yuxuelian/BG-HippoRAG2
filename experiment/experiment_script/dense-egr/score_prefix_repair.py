"""Offline verify repaired prefix pairs and score complete versions."""
import json,hashlib,statistics
from pathlib import Path
import numpy as np
from score_generic import em,f1,md5
A=Path('experiment/sealed/full1000-three-datasets-v1');R=Path('experiment/experiment_results/dense-egr/native-prefix-repair-v1');report={}
for ds,n in [('hotpotqa',67),('musique',90)]:
 root=R/ds;m=json.loads((root/'manifest.json').read_text());assert m['status']=='complete' and m['qa_usage']['completed']==2*n and m['qa_usage']['errors']==0
 gold={x['id']:x for x in map(json.loads,(A/ds/'gold-evaluation-only.jsonl').read_text().splitlines())};shared={x['id']:x for x in map(json.loads,Path(f'experiment/shared/00_1000_query/{ds}.jsonl').read_text().splitlines())};arms={};records={}
 for arm in ['dcs','native-matched']:
  rows={x['id']:x for x in [json.loads(p.read_text()) for p in (root/arm/'items').glob('*.json')]};assert len(rows)==1000;records[arm]=rows;scores=[]
  for i,x in rows.items():
   g=gold[i];ids=x['context_ids'];e={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']};scores.append({'id':i,'em':em(x['answer'],g['answers']),'token_f1':f1(x['answer'],g['answers']),'final_recall':len(e&set(ids))/len(e),'final_fcr':e<=set(ids),'k':len(ids)})
  arms[arm]={k:statistics.mean(x[k] for x in scores) for k in ['em','token_f1','final_recall','final_fcr','k']};(root/arm/'scores.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in scores))
 for i,d in records['dcs'].items():
  t=records['native-matched'][i];native=shared[i]['native_top20_cache']['result']['docs'];ids=['chunk-'+hashlib.md5(x.encode()).hexdigest() for x in native];assert d['context_ids'][:5]==ids[:5];assert t['context_ids']==ids[:len(d['context_ids'])]
  if not d.get('repaired'):
   old=A/ds/'runs/dense/items'/(hashlib.sha256(i.encode()).hexdigest()+'.json');assert old.read_bytes()==(root/'dcs/items'/(i+'.json')).read_bytes()
   old=A/'native-controls-v2'/ds/'full/native-matched/items'/(i+'.json');assert old.read_bytes()==(root/'native-matched/items'/(i+'.json')).read_bytes()
 ids=sorted(records['dcs']);diff=np.array([em(records['dcs'][i]['answer'],gold[i]['answers'])-em(records['native-matched'][i]['answer'],gold[i]['answers']) for i in ids]);rng=np.random.default_rng(42);draws=np.concatenate([rng.choice(diff,(100,1000)).mean(1) for _ in range(100)])
 report[ds]={'metrics':arms,'prefix_equal':1000,'k_equal':1000,'reused_per_arm':1000-n,'repaired_per_arm':n,'wins':int((diff>0).sum()),'ties':int((diff==0).sum()),'losses':int((diff<0).sum()),'delta_em':float(diff.mean()),'ci95':np.quantile(draws,[.025,.975]).tolist(),'bootstrap':10000,'seed':42,'scope':'cached Native prefix aligned; original appended Dense passages retained, not a newly reranked complete Dense5 selection'}
(R/'summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
