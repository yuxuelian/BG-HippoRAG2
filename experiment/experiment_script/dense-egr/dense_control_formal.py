"""HotpotQA shared-Dense control with success-only recovery and approved full copy."""
import argparse,copy,hashlib,json,shutil,subprocess,threading,time
from pathlib import Path
from review_supplement import Calls,totals,dense_select,bounded_map,hid
from repair_p0_inplace import ROOT,A,read,digest,sha,rows
OWNER=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022/dense-control'
SEALED=A/'hotpotqa'


def atomic(path,obj):
 assert path.resolve().is_relative_to(OWNER.resolve());path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_suffix('.tmp');temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2));temp.replace(path)
def item(root,i):return root/'items'/(hashlib.sha256(i.encode()).hexdigest()+'.json')
def valid(x,contract,i):return x.get('status')=='success' and x.get('contract')==contract and x.get('id')==i


def main():
 p=argparse.ArgumentParser();p.add_argument('--stage',choices=['smoke-1','smoke-100','full'],required=True);p.add_argument('--workers',type=int,default=10);p.add_argument('--approval',type=Path);a=p.parse_args()
 inp=read(SEALED/'p0-repair-input.json')['rows'];assert len(inp)==1000 and len({r['id'] for r in inp})==1000
 cfg=read(SEALED/'runs/egr/run-manifest.json');cfg=copy.deepcopy(cfg);cfg['base_config']['llm_cache_dir']=str(OWNER/'producer-cache')
 tree=subprocess.check_output(['git','rev-parse','HEAD:src'],cwd=ROOT,text=True).strip();assert tree==cfg['src_tree']
 assert not subprocess.check_output(['git','status','--porcelain','--','src'],cwd=ROOT,text=True).strip()
 contract=digest({'version':'dense-formal-v1','script':sha(__file__),'input':sha(SEALED/'p0-repair-input.json'),
  'index':cfg['index_manifest_sha256'],'src':tree,'config':cfg['base_config'],'model':cfg['model_identity']})
 out=OWNER/a.stage;mp=out/'run-manifest.json';selected=inp[:{'smoke-1':1,'smoke-100':100,'full':1000}[a.stage]]
 if a.stage=='smoke-100':assert read(OWNER/'smoke-1/run-manifest.json')['status']=='complete'
 if a.stage=='full':
  assert a.approval;approval=read(a.approval);prior=read(OWNER/'smoke-100/run-manifest.json')
  assert approval.get('approved') is True and approval.get('task')=='dense-control-full' and approval.get('count')==1000
  assert prior['status']=='complete' and approval['audit_sha256']==sha(OWNER/'smoke-100/run-manifest.json') and prior['contract']==contract
 if mp.exists():assert read(mp)['contract']==contract
 manifest={'status':'running','contract':contract,'stage':a.stage,'dataset':'hotpotqa','requested':len(selected),
  'workers':a.workers,'index_instances':1,'src_tree':tree,'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
  'model':cfg['model_identity'],'endpoint':cfg['endpoint'],'index_sha256':cfg['index_manifest_sha256'],
  'runtime_input_sha256':sha(SEALED/'p0-repair-input.json'),'gold_exposed_to_models':False,
  'max_new_qa_calls_full':2997,'scope':'one Dense selection per query shared by Dense5, DCS, equal-K Native',
  'latency_scope':'incremental shared-service measurements, not end-to-end speed comparison'}
 atomic(mp,manifest)
 # Copy successful smaller-stage records byte-for-byte. Full reuses the first100, never reruns.
 priorstage='smoke-100' if a.stage=='full' else 'smoke-1' if a.stage=='smoke-100' else None
 if priorstage:
  for r in selected[:100 if a.stage=='full' else 1]:
   src=item(OWNER/priorstage,r['id']);dest=item(out,r['id']);x=read(src);assert valid(x,contract,r['id'])
   if not dest.exists():dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest)
   assert sha(src)==sha(dest) and src.stat().st_ino!=dest.stat().st_ino
 # Validate and reuse the previously authorized smoke first item, with exact canonical DCS input.
 first=inp[0];dest=item(out,first['id'])
 if not dest.exists():
  oldroot=ROOT/'experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-5274306/dense-rerank5/smoke-1'
  oldmp=read(oldroot/'run-manifest.json');oldp=item(oldroot,first['id']);x=read(oldp)
  snap=read(SEALED/'p0-snapshots'/oldp.name)
  assert oldmp['status']=='complete' and oldmp['model']==cfg['model_identity'] and oldmp['src_tree']==tree
  assert oldmp['index_manifest_sha256']==cfg['index_manifest_sha256'] and x['snapshot_sha256']==sha(SEALED/'p0-snapshots'/oldp.name)
  assert x['variants']['dcs']['context_ids']==list(map(hid,snap['dense_docs']))
  assert all(oldmp['base_config'][k]==cfg['base_config'][k] for k in ['max_new_tokens','qa_top_k','qa_dense_candidate_top_k','qa_dense_top_k','llm_name'])
  x.update(contract=contract,status='success',reused_first_item={'path':str(oldp),'sha256':sha(oldp)},new_model_calls=0)
  atomic(dest,x)
 todo=[r for r in selected if not (item(out,r['id']).exists() and valid(read(item(out,r['id'])),contract,r['id']))]
 if not todo:
  manifest.update(status='complete',completed=len(selected),new_qa_calls=0,reused=len(selected));atomic(mp,manifest);print(manifest);return
 from factory import create
 from budget import BudgetedLLM
 from hipporag.utils.misc_utils import QuerySolution
 rag=None;meter=Calls();lock=threading.Lock();active=peak=0
 existing={name:rows(SEALED/'runs'/arm/'items') for name,arm in [('dcs','dense'),('native5','native5')]}
 existing['native-matched']=rows(A/'native-controls-v2/hotpotqa/full/native-matched/items')
 try:
  rag,evidence=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(OWNER/'cache'))
  guard=BudgetedLLM(rag.qa_llm,3*len(todo));guard.infer=meter.wrap(guard.infer,'qa');rag.qa_llm=guard;meter.patch_resources(rag)
  def one(r):
   nonlocal active,peak
   with lock:active+=1;peak=max(peak,active)
   try:
    start=time.monotonic();meter.start();dense,retrieval=dense_select(rag,r['question']);merged=list(dict.fromkeys(r['native20'][:5]+dense));matched=r['native20'][:len(merged)]
    variants={}
    for name,docs in [('dense-rerank5',dense),('dcs',merged),('native-matched',matched)]:
     ids=list(map(hid,docs));candidates=[]
     preferred=[name]+[source for source in existing if source!=name]
     for source in preferred:
      if source not in existing:continue
      path,x=existing[source][r['id']]
      if x['context_ids']==ids:candidates.append((path,x))
     if candidates:
      path,x=candidates[0];meta=x['metadata'];u=meta.get('native_metadata',meta)
      assert all(isinstance(u.get(k),int) for k in ['prompt_tokens','completion_tokens'])
      value={'answer':x['answer'],'raw':x.get('raw',''),'metadata':u,'context_ids':ids,'initial_context_ids':ids,
       'usage':{'calls':1,'prompt_tokens':u['prompt_tokens'],'completion_tokens':u['completion_tokens'],'new_api_calls':0},
       'reuse_source':{'path':str(path),'sha256':sha(path)}}
     else:
      n=len(meter.events());ans,raw,meta=rag._native_qa([QuerySolution(question=r['question'],docs=list(docs))])
      value={'answer':ans[0].answer,'raw':raw[0],'metadata':meta[0],'context_ids':ids,'initial_context_ids':ids,'usage':totals(meter.events()[n:])}
     value['context_chars']=sum(map(len,docs));variants[name]=value
    assert variants['dcs']['context_ids'][:5]==list(map(hid,r['native20'][:5])) and len(merged)==len(matched)
    atomic(item(out,r['id']),{'status':'success','id':r['id'],'question':r['question'],'contract':contract,
     'variants':variants,'retrieval':retrieval,'model_calls':meter.events(),'resource_calls':meter.resources(),
     'elapsed_seconds':time.monotonic()-start,'gold_exposed_to_models':False,'new_model_calls':len(meter.events())})
   except BaseException as exc:
    atomic(out/'failures'/(hashlib.sha256(r['id'].encode()).hexdigest()+'.json'),{'id':r['id'],'error':repr(exc)});raise
   finally:
    with lock:active-=1
  bounded_map(one,todo,a.workers)
  assert not guard.errors
  saved=[read(item(out,r['id'])) for r in selected];assert all(valid(x,contract,r['id']) for x,r in zip(saved,selected))
  manifest.update(status='complete',completed=len(saved),new_qa_calls=guard.completed,qa_usage=guard.report(),
   reuse_variants=sum('reuse_source' in v for x in saved for v in x['variants'].values()),peak_tasks=peak,preflight=evidence)
 except BaseException as e:manifest.update(status='failed',error=repr(e));raise
 finally:
  atomic(mp,manifest)
  if rag is not None and hasattr(rag,'close'):rag.close()
 print(json.dumps(manifest),flush=True)

if __name__=='__main__':main()
