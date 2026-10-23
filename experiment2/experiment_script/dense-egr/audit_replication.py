"""Recompute seed42 results from finalized items; refuse incomplete/foreign IDs."""
import hashlib,json,statistics,subprocess
from pathlib import Path
import numpy as np
from common import ROOT,SHARED,OUTPUT,atomic
from score_generic import em,f1

RUN='seed42-replication-v1'
DS=('hotpotqa','two_wiki','musique')

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def hid(title,text):return 'chunk-'+hashlib.md5((title.strip()+'\n'+text.strip()).encode()).hexdigest()
def items(path):
 result=[read(p) for p in (path/'items').glob('*.json')]
 assert len(result)==len({r['id'] for r in result})==1000,path
 return {r['id']:r for r in result}
def pair(a,b):
 delta=np.asarray(b,dtype=float)-np.asarray(a,dtype=float);rng=np.random.default_rng(42)
 draws=np.mean(delta[rng.integers(0,len(delta),size=(10000,len(delta)))],axis=1)
 return {'n':len(delta),'delta':float(np.mean(delta)),'ci95':np.quantile(draws,[.025,.975]).tolist(),
 'wins':int(sum(delta>0)),'ties':int(sum(delta==0)),'losses':int(sum(delta<0)),
 'bootstrap':'10000 paired resamples, numpy.default_rng42, percentile2.5/97.5'}
def verifier_events(row):
 if 'egr' in row:trace=row.get('egr',{}).get('egr',{})
 else:trace=row.get('metadata',{}).get('egr',{})
 return trace.get('events',[])

def main():
 report={'schema':'seed42-replication-audit-v1','source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'datasets':{},'gold_scope':'offline only','requested_per_condition':1000}
 for ds in DS:
  source=SHARED/'00_1000_query'/f'{ds}.jsonl';rows=[json.loads(l) for l in source.read_text().splitlines() if l.strip()];order=[r['id'] for r in rows]
  assert len(order)==len(set(order))==1000
  gold={r['id']:r for r in map(json.loads,(SHARED/'00_1000_query'/f'{ds}.official_gold_evidence.jsonl').read_text().splitlines())}
  assert set(gold)==set(order)
  evidence={i:{hid(e['title'],e['text']) for e in gold[i]['gold_evidence']['evidence']} for i in order}
  def score(records,manifest=None):
   assert set(records)==set(order)
   values=[]
   for i in order:
    r=records[i];assert r['question']==gold[i]['question'];assert r.get('gold_exposed_to_models',False) is False
    c=set(r['context_ids']);start=set(r.get('initial_context_ids',r['context_ids']));g=evidence[i];assert g
    values.append({'id':i,'em':em(r['answer'],gold[i]['answers']),'token_f1':f1(r['answer'],gold[i]['answers']),
     'final_recall':len(g&c)/len(g),'final_fcr':g<=c,'initial_k':len(r.get('initial_context_ids',r['context_ids'])),'final_k':len(r['context_ids'])})
   out={k:statistics.mean(v[k] for v in values) for k in values[0] if k!='id'}
   out.update(n=1000,qa_usage=(manifest or {}).get('qa_usage'),retrieval_usage=(manifest or {}).get('retrieval_usage'))
   return out,values
  conditions={};raw={};per={}
  for arm in ('native5','native10','native-matched','dense','egr','dense-egr','full-chain','egr-no-retrieval'):
   p=OUTPUT/RUN/ds/arm/'full';m=read(p/'run-manifest.json');assert m['status']=='complete' and m['completed']==1000 and not m.get('failed_ids')
   assert m['ordered_ids']==order and m['workers']==10
   assert Path(m['index_manifest']).resolve().is_relative_to((SHARED/'02_indexs').resolve())
   assert sha(m['index_manifest'])==m['index_manifest_sha256']
   rr=items(p);assert all(x.get('status')=='success' for x in rr.values());raw[arm]=rr
   conditions[arm],per[arm]=score(rr,m)
   conditions[arm]['p95_seconds']=float(np.quantile([r['elapsed_seconds'] for r in rr.values()],.95))
  for v in ('k1','k5','b1','b3'):
   p=OUTPUT/(RUN+'-'+v)/ds/'egr/full';m=read(p/'run-manifest.json');assert m['status']=='complete' and m['completed']==1000
   rr=items(p);raw[v]=rr;conditions[v],per[v]=score(rr,m)
  paired_root=OUTPUT/RUN/'paired'/ds/'full';pm=read(paired_root/'manifest.json');assert pm['status']=='complete' and pm['completed']==1000
  paired=items(paired_root)
  for i in order:
   assert paired[i]['baseline_answer']==raw['native5'][i]['answer']
   assert paired[i]['initial_context_ids']==raw['native5'][i]['initial_context_ids']
  pscore,pvalues=score(paired,pm)
  pairs={label:pair([v['em'] for v in per[a]],[v['em'] for v in per[b]]) for label,a,b in
   [('full_vs_native','native5','dense-egr'),('full_vs_egr','egr','dense-egr'),('dense_vs_matched','native-matched','dense')]}
  pairs['frozen']=pair([v['em'] for v in per['native5']],[v['em'] for v in pvalues])
  tp=fp=changes=fixes=harms=0
  noverifier={}
  for i in order:
   r=paired[i];baseline=em(r['baseline_answer'],gold[i]['answers']);tp+=bool(r['routed']) and not baseline;fp+=bool(r['routed']) and bool(baseline)
   before=r['answer'];found=[]
   for ev in verifier_events(r):
    if ev.get('kind')=='answer_consistency_check':
     a,b=ev['before'],ev['after'];changes+=a!=b;fixes+=not em(a,gold[i]['answers']) and em(b,gold[i]['answers']);harms+=em(a,gold[i]['answers']) and not em(b,gold[i]['answers']);found.append(a)
   if found:before=found[0]
   noverifier[i]={**r,'answer':before}
  wrong=1000-sum(v['em'] for v in per['native5'])
  pscore['gate']={'routed':tp+fp,'precision':tp/(tp+fp) if tp+fp else 0,'recall':tp/wrong if wrong else 0,
   'repair_rate':pairs['frozen']['wins']/wrong if wrong else 0,'harm':pairs['frozen']['losses'],'verifier':[changes,fixes,harms]}
  conditions['paired']=pscore
  conditions['no-verifier'],nv=score(noverifier)
  pairs['verifier']=pair([v['em'] for v in nv],[v['em'] for v in pvalues])
  cache_checks={}
  for arm,rr in raw.items():
   cache_checks[arm]={'native_prefix_mismatch':sum(rr[i]['initial_context_ids'][:5]!=['chunk-'+hashlib.md5(t.encode()).hexdigest() for t in row['native_top20_cache']['result']['docs'][:5]] for i,row in zip(order,rows)),
    'initial_vs_dense_mismatch':sum(rr[i]['initial_context_ids']!=raw['dense'][i]['initial_context_ids'] for i in order) if arm=='dense-egr' else None}
  assert all(len(r['native_top20_cache']['result']['docs'])==20 for r in rows)
  assert all(r.get('decomposed_questions') for r in rows)
  assert all(cache_checks[a]['native_prefix_mismatch']==0 for a in raw)
  pairs['same_initial_dcs_full']=sum(raw['dense'][i]['initial_context_ids']==raw['dense-egr'][i]['initial_context_ids'] for i in order)
  pairs['matched_count_mismatches']=sum(len(raw['native-matched'][i]['initial_context_ids'])!=len(raw['dense'][i]['initial_context_ids']) for i in order)
  assert pairs['matched_count_mismatches']==0
  supplement=OUTPUT/RUN/('dense-source-control' if ds=='hotpotqa' else 'dense-source-control-'+ds)/'full'
  if (supplement/'manifest.json').exists() and read(supplement/'manifest.json')['status']=='complete':
   rr=items(supplement);conditions['dense-source-control']={}
   for variant in ('dense-rerank5','dense','native-matched'):
    branch={i:{**rr[i],**rr[i]['variants'][variant]} for i in order}
    conditions['dense-source-control'][variant],vv=score(branch)
   variants={v:[em(rr[i]['variants'][v]['answer'],gold[i]['answers']) for i in order] for v in ('dense-rerank5','dense','native-matched')}
   pairs['dense_control_vs_dense5']=pair(variants['dense-rerank5'],variants['dense'])
   pairs['dense_control_vs_matched']=pair(variants['native-matched'],variants['dense'])
  attempts=[read(p) for p in (OUTPUT/'shared-decomposition'/ds).glob('*/attempt-*.json')]
  report['datasets'][ds]={'conditions':conditions,'paired_statistics':pairs,'cache_checks':cache_checks,
   'runtime_sha256':sha(OUTPUT/RUN/'prepared'/ds/'runtime.jsonl'),'input_sha256':sha(source),
   'decomposition':{'successful':sum(x.get('status')=='success' for x in attempts),'attempts':len(attempts),'failures':sum(x.get('status')=='failed' for x in attempts)},
   'build':read(OUTPUT.parent/'index-build-cost/index-build/build-cost-v1'/ds/'build_cost.json')}
  print(ds,{k:round(v['em'],4) for k,v in conditions.items() if isinstance(v,dict) and 'em' in v},'dcs_full_same',pairs['same_initial_dcs_full'],flush=True)
 atomic(OUTPUT/RUN/'final-audit.json',report)
 atomic(OUTPUT/RUN/'tables.json',{d:v['conditions'] for d,v in report['datasets'].items()})

if __name__=='__main__':main()
