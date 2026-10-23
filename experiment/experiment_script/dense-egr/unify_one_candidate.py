"""One-query complete selection snapshot; never infer Dense5 from deduped union.
Exactly one retrieval/rerank attempt; accept only exact canonical merged IDs.
"""
import argparse,copy,hashlib,json,os
from pathlib import Path
from repair_p0_inplace import ROOT,A,read,hid,sha
from review_supplement import dense_select,Calls,totals
QID='3hop1__24980_42197_18397';NAME=hashlib.sha256(QID.encode()).hexdigest()+'.json'
R=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022/dense-control'
D=R/'musique';W=D/'single-candidate-unification-v1'

def dump(p,x):p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2));os.replace(t,p)
def main():
 p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');a=p.parse_args()
 W.mkdir(parents=True,exist_ok=True);source=A/'musique/p0-snapshots'/NAME;snap=read(source)
 oldpath=D/'full/items'/NAME;old=read(oldpath);target=list(map(hid,snap['dense_docs']));selection=W/'complete-selection.json'
 cfg=copy.deepcopy(read(A/'musique/runs/egr/run-manifest.json'));cfg['base_config']['llm_cache_dir']=str(W/'producer-cache')
 from factory import create
 from budget import BudgetedLLM
 from hipporag.utils.misc_utils import QuerySolution
 rag=None
 try:
  rag,evidence=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(W/'cache'))
  meter=Calls();meter.start();guard=BudgetedLLM(rag.qa_llm,1);guard.infer=meter.wrap(guard.infer,'qa');rag.qa_llm=guard;meter.patch_resources(rag)
  if selection.exists():
   ss=read(selection);assert ss['canonical_snapshot_sha256']==sha(source)
   dense=[rag.chunk_embedding_store.get_row(i)['content'] for i in ss['selected_ids']]
  else:
   dense,retrieval=dense_select(rag,snap['question']);merged=list(dict.fromkeys(snap['native20'][:5]+dense))
   ss={'id':QID,'canonical_snapshot_sha256':sha(source),'native20_ids':list(map(hid,snap['native20'])),
    'canonical_merged_ids':target,'selected_ids':list(map(hid,dense)),'retrieval':retrieval,
    'merged_ids':list(map(hid,merged)),'match':list(map(hid,merged))==target,'provenance':'new single same-config selection, not recovery of missing historical Dense5',
    'attempts':1,'model_identity':cfg['model_identity'],'index_manifest_sha256':cfg['index_manifest_sha256'],
    'resource_calls':meter.resources(),'preflight':evidence}
   dump(selection,ss)
  assert ss['match'] and ss['merged_ids']==target,'single complete selection does not reproduce canonical union; no retry/overwrite'
  assert len(ss['selected_ids'])==len(set(ss['selected_ids']))==5
  if not a.apply:print(json.dumps(ss,indent=2));return
  repaired=W/'repaired-item.json'
  if repaired.exists():record=read(repaired)
  else:
   record=copy.deepcopy(old);record['retrieval']=copy.deepcopy(ss['retrieval']);record['snapshot_unification']={'path':str(selection),'sha256':sha(selection),'canonical_snapshot_sha256':sha(source),'new_qa_bound':1}
   docs={'dense-rerank5':dense,'dcs':snap['dense_docs'],'native-matched':snap['native20'][:len(target)]}
   canonical={'dcs':A/'musique/runs/dense/items'/NAME,'native-matched':A/'native-controls-v2/musique/full/native-matched/items'/(QID+'.json')}
   # Some native-control filenames are raw IDs, locate by ID without assuming schema.
   if not canonical['native-matched'].exists():
    canonical['native-matched']=next(p for p in (A/'native-controls-v2/musique/full/native-matched/items').glob('*.json') if read(p)['id']==QID)
   for key,contexts in docs.items():
    ids=list(map(hid,contexts));v=copy.deepcopy(old['variants'][key]);matches=[]
    if key in canonical:matches.append(canonical[key])
    if ids==old['variants'][key]['context_ids']:
     matches.append(oldpath)
    used=False
    for path in matches:
     src=read(path);sv=src['variants'][key] if 'variants' in src else src
     if sv['context_ids']!=ids:continue
     v=copy.deepcopy(sv)
     if 'variants' not in src:
      meta=sv['metadata'].get('native_metadata',sv['metadata']);v={'answer':sv['answer'],'raw':sv.get('raw',''),'metadata':meta,'context_ids':ids,'initial_context_ids':ids,
       'usage':{'calls':1,'prompt_tokens':meta['prompt_tokens'],'completion_tokens':meta['completion_tokens'],'new_api_calls':0}}
     v['reuse_source']={'path':str(path),'sha256':sha(path)};used=True;break
    if not used:
     before=len(meter.events());ans,raw,meta=rag._native_qa([QuerySolution(question=snap['question'],docs=contexts)])
     v={'answer':ans[0].answer,'raw':raw[0],'metadata':meta[0],'context_ids':ids,'initial_context_ids':ids,'usage':totals(meter.events()[before:])}
    v['context_chars']=sum(map(len,contexts));record['variants'][key]=v
   record['offline_candidate_unification']={'new_qa_usage':guard.report(),'model_calls':meter.events(),'source':'one compatible complete selection; no Gold influence'}
   dump(repaired,record)
  changed=[]
  for stage in ['smoke-1','smoke-100','full']:
   path=D/stage/'items'/NAME
   if not path.exists():continue
   backup=W/'original'/stage/NAME
   if not backup.exists():backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(path.read_bytes())
   before=read(path);before['variants']=copy.deepcopy(record['variants']);before['retrieval']=copy.deepcopy(record['retrieval']);before['snapshot_unification']=record['snapshot_unification'];before['offline_candidate_unification']=record['offline_candidate_unification']
   dump(path,before);changed.append(str(path))
  for stage in ['smoke-100','full']:
   for name in ['offline-metrics.json','per-item-scores.json']:
    path=D/stage/name;backup=W/'original'/stage/name
    if not backup.exists():backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(path.read_bytes())
  dump(W/'apply-audit.json',{'id':QID,'status':'applied','selection_sha256':sha(selection),'changed':changed,'canonical_dcs_ids':target,'new_qa_usage':record['offline_candidate_unification']['new_qa_usage']})
  print(read(W/'apply-audit.json'))
 finally:
  if rag is not None and hasattr(rag,'close'):rag.close()
if __name__=='__main__':main()
