"""New experiment workspace and deterministic offline planning only."""
import argparse,json,hashlib,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
import os
# Self-contained workspace: all corpora, indexes, Gold sidecars and configs live
# inside this worktree, so the experiment does not depend on any other checkout.
SHARED=Path(os.environ.get('DEGR_SHARED', ROOT/'experiment2/shared'))
assert SHARED.is_dir(), f'missing local shared root: {SHARED}'
OUTPUT=ROOT/'experiment2/experiment_results/dense-egr'
DATASETS=('hotpotqa','two_wiki','musique')
ARMS={'native5':{'dense_enabled':False,'egr_enabled':False},'dense':{'dense_enabled':True,'egr_enabled':False},'egr':{'dense_enabled':False,'egr_enabled':True},'dense-egr':{'dense_enabled':True,'egr_enabled':True}}
def atomic(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def plan():
 return {'schema':'dense-egr-design-v1','datasets':DATASETS,'arms':ARMS,'native_initial_k':5,'dense_candidates':30,'dense_retained':5,'bridge_top_k':3,'bridge_budget':'n+2','workers':10,'dataset_processes':'serial','arms_schedule':'serial','gates':['smoke-1','smoke-100','human approval','full'],'gold_use':'offline scoring and sufficiency strata only','experiments':{'main':['HippoRAG2','CatRAG','PropRAG','dense-egr'],'ablation':list(ARMS),'coverage':['native5','native-matched','dense'],'sufficiency':['initial_complete','initial_incomplete'],'reasoning':['native5','full-chain','egr-no-retrieval','egr'],'sensitivity':{'dense_retained':[0,3,5,10],'bridge_top_k':[1,3,5],'bridge_budget':['n+1','n+2','n+3']},'resources':['prompt_tokens','completion_tokens','calls','p50','p95','failures','routing','paired_semantic_delta']},'output_root':str(OUTPUT),'shared_root':str(SHARED),'execution_status':'design only; no model run authorized by this planning task'}
def execute(stage):
 ap=argparse.ArgumentParser();ap.add_argument('--write-plan',action='store_true');ap.add_argument('--runtime',type=Path);ap.add_argument('--predictions',type=Path);ap.add_argument('--gold',type=Path);a=ap.parse_args()
 if a.write_plan:atomic(OUTPUT/'design/experiment-plan.json',plan());print(OUTPUT/'design/experiment-plan.json');return
 if stage=='preflight':
  if not a.runtime:ap.error('--runtime required')
  rows=[json.loads(l) for l in a.runtime.read_text().splitlines() if l.strip()]
  assert len({r['id'] for r in rows})==len(rows)
  assert all(set(r)=={'id','question'} for r in rows),'runtime input must be question-only'
  print(json.dumps({'n':len(rows),'ids_sha256':hashlib.sha256(json.dumps([r['id'] for r in rows]).encode()).hexdigest(),'runtime_schema_valid':True}));return
 if stage=='sufficiency':
  if not a.predictions or not a.gold:ap.error('--predictions and --gold required; offline only')
  rows=[json.loads(l) for l in a.predictions.read_text().splitlines() if l.strip()];gold={r['id']:set(r['gold_context_ids']) for r in map(json.loads,a.gold.read_text().splitlines())};out=[]
  for r in rows:
   g=gold[r['id']];assert g
   initial=set(r['initial_context_ids']);final=set(r['context_ids'])
   out.append({'id':r['id'],'initial_complete':g<=initial,'final_complete':g<=final,'initial_recall':len(g&initial)/len(g),'final_recall':len(g&final)/len(g),'bridging_completed':not(g<=initial) and g<=final})
  atomic(OUTPUT/'analysis/sufficiency.json',out);print('offline strata',len(out));return
 print(json.dumps({'stage':stage,'contract':plan()['experiments'],'runtime_entry':'runtime.py --manifest SITE.json --arm ARM --stage smoke-1 --run-id ID','offline_statistics':'paired_statistics.py --baseline SCORES.json --candidate SCORES.json --name NAME','status':'design registered; runtime and statistics are explicit separate commands'},ensure_ascii=False,indent=2))
