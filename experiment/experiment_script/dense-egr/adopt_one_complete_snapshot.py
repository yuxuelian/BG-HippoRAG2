"""Explicitly approved one-item new complete snapshot, not recovered historical selection."""
import copy,hashlib,json,os
from pathlib import Path
from repair_p0_inplace import ROOT,A,read,hid,sha,digest
from unify_one_candidate import QID,NAME,R,D,W
B=W/'adoption-original-backup'
def save(p,x):
 assert p.is_relative_to(ROOT)
 rel=p.relative_to(ROOT);b=B/rel
 if p.exists() and not b.exists():b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(p.read_bytes())
 parent=p.parent
 while not parent.exists():parent=parent.parent
 if not os.access(parent,os.W_OK):parent.chmod(0o755)
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.adopt-tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2));os.replace(tmp,p)
def main():
 sel=read(W/'complete-selection.json');assert len(sel['selected_ids'])==5
 snap_path=A/'musique/p0-snapshots'/NAME;s=read(snap_path);old_s=copy.deepcopy(s);supp=read(D/'full/items'/NAME)
 assert supp['retrieval']['selected_ids']==sel['selected_ids'];assert supp['variants']['dcs']['context_ids']==sel['merged_ids']
 matched_dir=A/'native-controls-v2/musique/full/native-matched/items';mp=next(p for p in matched_dir.glob('*.json') if read(p)['id']==QID)
 dp=A/'musique/runs/dense/items'/NAME;ep=A/'musique/runs/dense-egr/items'/NAME
 dv=copy.deepcopy(supp['variants']['dcs']);mv=copy.deepcopy(supp['variants']['native-matched'])
 s['dense_docs']=[next(t for t in old_s['native20']+old_s['dense_docs'] if hid(t)==i) if any(hid(t)==i for t in old_s['native20']+old_s['dense_docs']) else None for i in sel['merged_ids']]
 from factory import create
 from hipporag.utils.misc_utils import QuerySolution
 from hipporag.egr_gate import decide
 from hipporag.egr_adapter import run_chain
 from budget import BudgetedLLM
 cfg=read(A/'musique/runs/egr/run-manifest.json');cfg['subqueries']=str(A/'musique/p0-cached-plans.json')
 rag=None
 try:
  rag,_=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':True},output_root=str(W/'adoption-cache'))
  guard=BudgetedLLM(rag.qa_llm,40);rag.qa_llm=guard
  rg=BudgetedLLM(rag.extraction_llm,20)
  if rag.rerank_filter is not None:rag.rerank_filter.llm_infer_fn=rg.infer
  s['dense_docs']=[rag.chunk_embedding_store.get_row(i)['content'] for i in sel['merged_ids']]
  assert list(map(hid,list(dict.fromkeys(s['native20'][:5]+[rag.chunk_embedding_store.get_row(i)['content'] for i in sel['selected_ids']]))))==sel['merged_ids']
  assert mv['context_ids']==list(map(hid,s['native20'][:len(s['dense_docs'])]))
  s['dense']={'answer':dv['answer'],'metadata':dv['metadata'],'raw':dv.get('raw',''),'source':str(D/'full/items'/NAME),'reused':True}
  s['dense_source']=str(W/'complete-selection.json');s['complete_dense_top5_ids']=sel['selected_ids'];s['snapshot_revision']={'authorization':'user selected option 2','meaning':'new single-item complete selection; old6 preserved','old_snapshot_sha256':sha(snap_path)}
  decision=decide(s['question'],dv['answer'],s['dense_docs']);resultpath=W/'adopted-combination-result.json'
  if resultpath.exists():comb=read(resultpath)
  elif decision.route_to_repair:
   rag.global_config.egr_subqueries.bind_id(QID);sol,raw,meta=run_chain(rag,QuerySolution(question=s['question'],docs=s['dense_docs']),s['dense_docs'])
   meta.update(native_answer=dv['answer'],native_metadata=dv['metadata'],egr_chain_called=True,egr_gate=decision.to_dict())
   comb={'id':QID,'question':s['question'],'answer':sol.answer,'raw':raw,'trace':sol.qa_trace,'metadata':meta,'initial_context_ids':sel['merged_ids'],'context_ids':list(map(hid,sol.docs))}
   save(resultpath,comb)
  else:
   comb={'id':QID,'question':s['question'],'answer':dv['answer'],'raw':dv.get('raw',''),'trace':None,'metadata':{**dv['metadata'],'native_answer':dv['answer'],'native_metadata':dv['metadata'],'egr_chain_called':False,'egr_gate':decision.to_dict()},'initial_context_ids':sel['merged_ids'],'context_ids':sel['merged_ids']}
   save(resultpath,comb)
  save(snap_path,s)
  dense={'id':QID,'question':s['question'],'answer':dv['answer'],'raw':dv.get('raw',''),'trace':None,'metadata':dv['metadata'],'initial_context_ids':sel['merged_ids'],'context_ids':sel['merged_ids'],'arm':'dense','native_cache_hit':True,'status':'success','snapshot_revision':s['snapshot_revision']}
  save(dp,dense);comb.update(arm='dense-egr',native_cache_hit=True,status='success',snapshot_revision=s['snapshot_revision']);save(ep,comb)
  match={'id':QID,'question':s['question'],'answer':mv['answer'],'raw':mv.get('raw',''),'metadata':mv['metadata'],'initial_context_ids':mv['context_ids'],'context_ids':mv['context_ids'],'status':'success','snapshot_revision':s['snapshot_revision']};save(mp,match)
  for stage in ['smoke-100','full']:
   p=D/stage/'items'/NAME;x=read(p);x['complete_snapshot_revision']={'path':str(W/'complete-selection.json'),'sha256':sha(W/'complete-selection.json'),'canonical_snapshot':str(snap_path)}
   for key,source in [('dcs',dp),('native-matched',mp)]:
    x['variants'][key]['reuse_source']={'path':str(source),'sha256':sha(source)}
   save(p,x)
  for arm,source in [('dcs',dp),('native-matched',mp)]:
   dd=A/'native-prefix-repair-v1/musique'/arm/'items';target=next(p for p in dd.glob('*.json') if read(p)['id']==QID);save(target,read(source))
  audit={'status':'applied','id':QID,'authorization':'user 2','old_k':len(old_s['dense_docs']),'new_k':len(s['dense_docs']),'complete_dense5':sel['selected_ids'],'qa_usage':guard.report(),'retrieval_usage':rg.report(),'initial_qa_reused':2,'dense_only_reused':True}
  save(W/'adoption-audit.json',audit);print(json.dumps(audit,indent=2))
 finally:
  if rag is not None and hasattr(rag,'close'):rag.close()
if __name__=='__main__':main()
