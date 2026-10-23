"""Offline Dense control accounting and paired same-ID evidence/answer audit."""
import argparse,collections,json
from pathlib import Path
import numpy as np
from dense_control_formal import OWNER,SEALED,read,item,sha,atomic
from score_generic import em,f1,md5

def paired(xs):
 x=np.array(xs);rng=np.random.default_rng(42);draws=np.concatenate([rng.choice(x,(100,len(x))).mean(1) for _ in range(100)])
 return {'delta':float(x.mean()),'ci95':np.quantile(draws,[.025,.975]).tolist(),'wins':int((x>0).sum()),'ties':int((x==0).sum()),'losses':int((x<0).sum()),'bootstrap':10000,'seed':42}

def main():
 global OWNER,SEALED
 p=argparse.ArgumentParser();p.add_argument('--dataset',choices=['hotpotqa','two_wiki','musique'],default='hotpotqa');p.add_argument('--stage',choices=['smoke-100','full'],required=True);a=p.parse_args()
 if a.dataset!='hotpotqa':
  from repair_p0_inplace import A
  OWNER=OWNER/a.dataset;SEALED=A/a.dataset
 root=OWNER/a.stage;m=read(root/'run-manifest.json');assert m['status']=='complete'
 inp=read(SEALED/'p0-repair-input.json')['rows'][:100 if a.stage=='smoke-100' else 1000]
 gold={g['id']:g for g in map(json.loads,(SEALED/'gold-evaluation-only.jsonl').read_text().splitlines())};scores=[];resources=collections.Counter()
 for r in inp:
  x=read(item(root,r['id']));assert x['contract']==m['contract'] and x['status']=='success';g=gold[r['id']];expected={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']}
  variants={}
  for name,v in x['variants'].items():
   ids=v['context_ids'];assert len(ids)==len(set(ids))
   variants[name]={'em':em(v['answer'],g['answers']),'f1':f1(v['answer'],g['answers']),'e_r':len(expected&set(ids))/len(expected),'fcr':int(expected<=set(ids)),
     **{f'recall_at_{k}':len(expected&set(ids[:k]))/len(expected) for k in [1,2,5]},'k':len(ids),
     'qa_calls':v['usage']['calls'],'prompt_tokens':v['usage']['prompt_tokens'],'completion_tokens':v['usage']['completion_tokens']}
  assert x['variants']['dense-rerank5']['context_ids']==x['retrieval']['selected_ids']
  assert x['variants']['dcs']['context_ids'][:5]==['chunk-'+__import__('hashlib').md5(t.encode()).hexdigest() for t in r['native20'][:5]]
  assert len(x['variants']['dcs']['context_ids'])==len(x['variants']['native-matched']['context_ids'])
  # Imported first-item calls are historical, not new calls in this formal invocation.
  for c in ([] if x.get('reused_first_item') else x.get('model_calls',[])):
   if not c.get('cache_hit'):resources['new_qa_calls']+=1;resources['new_prompt_tokens']+=c['prompt_tokens'];resources['new_completion_tokens']+=c['completion_tokens']
  for c in ([] if x.get('reused_first_item') else x.get('resource_calls',[])):resources[c['component']+'_calls']+=c.get('calls',1)
  scores.append({'id':r['id'],'variants':variants,'source_sha256':sha(item(root,r['id']))})
 names=['dense-rerank5','dcs','native-matched'];result={'dataset':a.dataset,'stage':a.stage,'n':len(scores),'requested':len(inp),'completed':len(scores),'failed':0,'duplicate':0,'gold_scope':'offline after generation','summary':{},'resources':dict(resources),'manifest_sha256':sha(root/'run-manifest.json')}
 for name in names:
  result['summary'][name]={k:sum(x['variants'][name][k] for x in scores)/len(scores) for k in scores[0]['variants'][name]}
 ordered=sorted(scores,key=lambda r:r['id']);result['paired']={}
 for left in ['dense-rerank5','native-matched']:
  result['paired']['dcs-minus-'+left]=paired([x['variants']['dcs']['em']-x['variants'][left]['em'] for x in ordered])
 result['protocol']={'shared_dense_selection':True,'native_prefix_match':True,'matched_k':True,'one_index':True,'workers':m['workers'],'peak_tasks':m.get('peak_tasks')}
 atomic(root/'offline-metrics.json',result);atomic(root/'per-item-scores.json',scores);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
