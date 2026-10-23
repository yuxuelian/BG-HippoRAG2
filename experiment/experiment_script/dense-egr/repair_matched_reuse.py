"""Offline-only Native-Matched same-evidence canonical reuse correction, rollback-safe."""
import argparse,copy,hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];A=ROOT/'experiment/sealed/full1000-three-datasets-v1'
R=ROOT/'experiment/experiment_results/dense-egr/review-closure-20261022/dense-control'
B=R/'matched-reuse-original-backup-v1'

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def backup(p):
 dest=B/p.relative_to(R)
 if not dest.exists():dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
 return dest

def write(p,x):
 backup(p);tmp=p.with_name(p.name+'.matched-tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2));os.replace(tmp,p)

def canonical_variant(old,source,path):
 assert old['context_ids']==source['context_ids']
 meta=source['metadata'];usage=meta.get('native_metadata',meta)
 assert all(isinstance(usage.get(k),int) for k in ['prompt_tokens','completion_tokens'])
 v=copy.deepcopy(old);v.update(answer=source['answer'],raw=source.get('raw',''),metadata=copy.deepcopy(usage),
  usage={'calls':1,'prompt_tokens':usage['prompt_tokens'],'completion_tokens':usage['completion_tokens'],'new_api_calls':0},
  reuse_source={'path':str(path),'sha256':sha(path)},
  matched_reuse_correction={'version':'same-condition-v1','new_model_calls':0,'rule':'same ordered evidence prefers canonical Native-Matched'})
 return v

def main():
 p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');a=p.parse_args();assert a.apply
 report={}
 for ds in ['hotpotqa','two_wiki','musique']:
  root=R if ds=='hotpotqa' else R/ds
  sources={x['id']:(p,x) for p in (A/'native-controls-v2'/ds/'full/native-matched/items').glob('*.json') for x in [read(p)]}
  stats={'answer_changes':[],'usage_only_changes':[],'different_evidence_preserved':[],'files':[]}
  for path in sorted((root/'full/items').glob('*.json')):
   x=read(path);sp,src=sources[x['id']];v=x['variants']['native-matched']
   if v['context_ids']!=src['context_ids']:
    stats['different_evidence_preserved'].append({'id':x['id'],'sha256':sha(path)});continue
   u=src['metadata'].get('native_metadata',src['metadata'])
   changed=v['answer']!=src['answer'];usage_diff=any(v['usage'][k]!=u[k] for k in ['prompt_tokens','completion_tokens'])
   # Normalize provenance too: canonical same-name source wins even if values coincide.
   source_diff=(v.get('reuse_source') or {}).get('path')!=str(sp)
   if not (changed or usage_diff or source_diff):continue
   if changed:stats['answer_changes'].append(x['id'])
   elif usage_diff:stats['usage_only_changes'].append(x['id'])
   corrected=canonical_variant(v,src,sp)
   for stage in ['smoke-1','smoke-100','full']:
    dest=root/stage/'items'/path.name
    if not dest.exists():continue
    before=read(dest)
    # Only canonical Native-Matched changes; candidates and every other branch immutable.
    assert before['variants']['native-matched']['context_ids']==v['context_ids']
    updated=copy.deepcopy(before);updated['variants']['native-matched']=copy.deepcopy(corrected)
    oldhash=sha(dest);write(dest,updated)
    stats['files'].append({'path':str(dest),'before_sha256':oldhash,'after_sha256':sha(dest),'backup':str(B/dest.relative_to(R))})
  # Immutable execution manifests describe the historical runtime; correction is derived offline.
  for stage in ['smoke-100','full']:
   for name in ['offline-metrics.json','per-item-scores.json','publication-audit.json']:
    p=root/stage/name
    if p.exists():backup(p)
   mp=root/stage/'run-manifest.json';assert read(mp)['status']=='complete'
  report[ds]=stats
 # Existing report backups preserve the prior published context/metric audit.
 for p in [R/'three-dataset-publication-audit.json']:
  if p.exists():backup(p)
 dest=R/'matched-reuse-correction-v1.json';assert not dest.exists();dest.write_text(json.dumps({'status':'corrected_pending_rescore','model_calls':0,'execution_manifests':'retained unchanged; offline canonicalization sidecar supersedes old derived branch values','datasets':report},ensure_ascii=False,indent=2))
 print(json.dumps({ds:{k:len(v) for k,v in x.items()} for ds,x in report.items()},indent=2))

if __name__=='__main__':main()
