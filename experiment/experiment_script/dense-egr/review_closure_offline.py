"""Offline current-main-table paired CIs and verifier-workload inventory; zero model calls."""
import hashlib,json
from pathlib import Path
import numpy as np
from score_generic import em,f1
ROOT=Path(__file__).resolve().parents[3]
A=ROOT/'experiment/sealed/full1000-three-datasets-v1'
OUT=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def ci(diff):
 rng=np.random.default_rng(42);x=np.array(diff);draws=np.concatenate([rng.choice(x,(100,len(x))).mean(1) for _ in range(100)])
 return {'delta':float(x.mean()),'ci95':np.quantile(draws,[.025,.975]).tolist(),'wins':int((x>0).sum()),'ties':int((x==0).sum()),'losses':int((x<0).sum()),'n':len(x),'bootstrap':10000,'seed':42,'id_order':'lexicographic'}

def main():
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/'main-baseline-paired-ci.json';assert not dest.exists()
 report={};inventory={}
 for ds in ['hotpotqa','two_wiki','musique']:
  gold={x['id']:x for x in map(json.loads,(A/ds/'gold-evaluation-only.jsonl').read_text().splitlines())}
  bg={x['id']:x for x in [read(p) for p in (A/ds/'runs/dense-egr/items').glob('*.json')]}
  native={x['id']:x for x in [read(p) for p in (A/ds/'runs/native5/items').glob('*.json')]}
  prop=ROOT.parent/'baseline/PropRAG/experiment/experiment_results/rerun-20261021/full'/ds
  scores=[json.loads(l) for l in (prop/'per-query-offline-metrics.jsonl').read_text().splitlines()]
  candidates={'HippoRAG2':{i:{'em':em(x['answer'],gold[i]['answers']),'token_f1':f1(x['answer'],gold[i]['answers'])} for i,x in native.items()},
    'PropRAG-reimpl.':{x['query_id']:x for x in scores}}
  catpath=ROOT.parent/'baseline/CatRAG/experiment/experiment_results/rerun-20261021-full'/ds/'offline-metrics.json';cat=read(catpath)
  candidates['CatRAG']={x['id']:{'em':x['em'],'token_f1':x['f1']} for x in cat['per_item']}
  assert len(bg)==len(gold)==1000
  for rs in candidates.values():assert len(rs)==1000 and rs.keys()==bg.keys()
  means={name:sum(float(x['em']) for x in rs.values())/1000 for name,rs in candidates.items()}
  selected=max(means,key=means.get);external=max((n for n in means if n!='HippoRAG2'),key=means.get)
  comparisons={}
  for name in dict.fromkeys([selected,external]):
   rs=candidates[name];ids=sorted(bg)
   comparisons[name]={'em':ci([em(bg[i]['answer'],gold[i]['answers'])-float(rs[i]['em']) for i in ids]),
    'token_f1':ci([f1(bg[i]['answer'],gold[i]['answers'])-float(rs[i]['token_f1']) for i in ids]),
    'scope':'paired difference of observed predictions; not equal-budget causal superiority'}
  report[ds]={'baseline_em':means,'strongest_including_native':selected,'strongest_external':external,'comparisons':comparisons,
    'source_sha256':{str(prop/'per-query-offline-metrics.jsonl'):sha(prop/'per-query-offline-metrics.jsonl'),str(catpath):sha(catpath)}}
  counts={'total':0,'bypass':0,'routed':0,'one_verifier_boundary':0,'missing_boundary':0}
  for p in (A/ds/'runs/egr/items').glob('*.json'):
   x=read(p);counts['total']+=1;route=x['metadata'].get('egr_chain_called',False);counts['routed']+=route;counts['bypass']+=not route
   events=[e for e in (x.get('trace') or {}).get('events',[]) if e.get('kind')=='answer_consistency_check']
   counts['one_verifier_boundary']+=len(events)==1;counts['missing_boundary']+=route and len(events)!=1
  assert counts['total']==1000 and counts['missing_boundary']==0
  inventory[ds]=counts
 dest.write_text(json.dumps(report,ensure_ascii=False,indent=2));(OUT/'verifier-inventory.json').write_text(json.dumps(inventory,indent=2));print(json.dumps(report,indent=2));print('INVENTORY',inventory)

if __name__=='__main__':main()
