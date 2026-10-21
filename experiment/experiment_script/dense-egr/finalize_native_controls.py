"""Offline audit, evaluation, paired statistics and sealing. No model calls."""
import json,hashlib,statistics,shutil,os
from pathlib import Path
import numpy as np
from score_generic import em,f1,md5
O=Path('experiment/experiment_results/dense-egr/native-controls-v2');A=Path('experiment/sealed/full1000-three-datasets-v1');report={}
def read(p):return json.loads(p.read_text())
for ds in ['hotpotqa','two_wiki','musique']:
 root=O/ds;m=read(root/'full/manifest.json');assert m['status']=='complete' and m['qa_usage']['completed']==2000 and m['qa_usage']['errors']==0
 gold={x['id']:x for x in map(json.loads,(A/ds/'gold-evaluation-only.jsonl').read_text().splitlines())};runtime=[json.loads(l) for l in (A/ds/'prepared/runtime.jsonl').read_text().splitlines()];ids=[x['id'] for x in runtime];assert len(set(ids))==1000
 data={};usage={'prompt_tokens':0,'completion_tokens':0};snaps={i:read(root/'snapshots'/(i+'.json')) for i in ids}
 for arm in ['native10','native-matched']:
  files=list((root/'full'/arm/'items').glob('*.json'));assert len(files)==1000;rows={read(p)['id']:read(p) for p in files};assert set(rows)==set(ids);scored=[]
  for i in ids:
   x=rows[i];snap=snaps[i];k=10 if arm=='native10' else snap['matched_k'];docs=snap['native20'][:k];assert x['context_k']==k and x['context_ids']==['chunk-'+hashlib.md5(t.encode()).hexdigest() for t in docs];assert x['snapshot_sha256']==hashlib.sha256((root/'snapshots'/(i+'.json')).read_bytes()).hexdigest();assert not x['gold_exposed'];g=gold[i];e={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']};meta=x['metadata']
   assert all(isinstance(meta.get(f),int) and meta[f]>=0 for f in usage)
   for f in usage:usage[f]+=meta[f]
   scored.append({'id':i,'em':em(x['answer'],g['answers']),'token_f1':f1(x['answer'],g['answers']),'final_recall':len(e&set(x['context_ids']))/len(e),'final_fcr':e<=set(x['context_ids']),'context_k':k,'prompt_tokens':meta['prompt_tokens'],'completion_tokens':meta['completion_tokens'],'elapsed_seconds':x['elapsed_seconds']})
  data[arm]={f:statistics.mean(x[f] for x in scored) for f in ['em','token_f1','final_recall','final_fcr','context_k']};data[arm].update(n=1000,sf1=None,qa_calls=1000,prompt_tokens=sum(x['prompt_tokens'] for x in scored),completion_tokens=sum(x['completion_tokens'] for x in scored),p95=sorted(x['elapsed_seconds'] for x in scored)[949],output_limit_hits=sum(x['completion_tokens']>=2000 for x in scored));(root/'full'/arm/'scores.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in scored))
  if arm=='native-matched':matched={x['id']:x for x in scored}
 assert all(usage[f]==m['qa_usage'][f] for f in usage)
 dcs={read(p)['id']:read(p) for p in (A/ds/'runs/dense/items').glob('*.json')};assert set(dcs)==set(ids);diff=np.array([em(dcs[i]['answer'],gold[i]['answers'])-matched[i]['em'] for i in ids]);rng=np.random.default_rng(42);draws=np.concatenate([rng.choice(diff,size=(100,1000),replace=True).mean(axis=1) for _ in range(100)])
 data['dcs_vs_matched']={'direction':'DCS minus Native-Matched','wins':int((diff>0).sum()),'ties':int((diff==0).sum()),'losses':int((diff<0).sum()),'delta_em':float(diff.mean()),'ci95':np.quantile(draws,[.025,.975]).tolist(),'bootstrap':10000,'seed':42,'historical_native_prefix_matches':sum(x['historical_native_prefix_match'] for x in snaps.values()),'comparability':'same IDs and per-question passage count, not necessarily identical historical retrieval start; no causal attribution where prefix differs'}
 report[ds]=data
(O/'summary.json').write_text(json.dumps(report,indent=2));dest=A/'native-controls-v2';assert not dest.exists();A.chmod(0o755)
try:shutil.move(str(O),dest)
finally:A.chmod(0o555)
files=[]
for p in sorted(dest.rglob('*')):
 if p.is_file():files.append({'path':str(p.relative_to(dest)),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(dest/'SEALED.json').write_text(json.dumps({'schema':'native-controls-extension-v1','files':files,'rule':'immutable'},indent=2))
for p in dest.rglob('*'):p.chmod(0o555 if p.is_dir() else 0o444)
dest.chmod(0o555)
for x in files:assert hashlib.sha256((dest/x['path']).read_bytes()).hexdigest()==x['sha256']
print(json.dumps(report,indent=2))
