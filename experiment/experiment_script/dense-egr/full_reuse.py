"""Offline full-prefix preparation, compatibility and copy audit; never runs models.

prepare: project id/question only from an ordered source (Gold never copied).
verify: compare immutable identity fields and prefix membership.
copy: copy successful 100 items, verify byte hashes, never move or overwrite.
"""
import argparse,hashlib,json,shutil
from pathlib import Path
from common import OUTPUT,atomic
from same_evidence import digest,baseline_records,item_path,read

def prepare(a):
 rows=[json.loads(l) for l in a.source.read_text().splitlines() if l.strip()]
 projected=[{'id':r['id'],'question':r['question']} for r in rows]
 if len(projected)<100 or len({r['id'] for r in projected})!=len(projected):raise ValueError('invalid full IDs')
 prefix=[json.loads(l) for l in a.prefix.read_text().splitlines() if l.strip()]
 if len(prefix)!=100 or projected[:100]!=prefix:raise ValueError('immutable first-100 prefix mismatch')
 target=a.output;target.resolve().relative_to(OUTPUT.resolve());
 if target.exists():raise ValueError('output exists')
 target.parent.mkdir(parents=True,exist_ok=True);target.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in projected))
 print(json.dumps({'count':len(projected),'sha256':digest(target),'prefix_sha256':digest(a.prefix),'gold_exposed':False}))

def audit(a,copy=False):
 smoke=read(a.smoke/'run-manifest.json');full=read(a.full_manifest)
 keys=['dataset','model_identity','index_manifest_sha256','prompt_hash','config_hash','comparability_key','arm','switches']
 for key in keys:
  if smoke.get(key)!=full.get(key):raise ValueError('incompatible '+key)
 _,records=baseline_records(a.smoke,a.prefix) if smoke['arm']=='native5' else (None,None)
 rows=[json.loads(l) for l in a.full_runtime.read_text().splitlines() if l.strip()]
 prefix=[json.loads(l) for l in a.prefix.read_text().splitlines() if l.strip()]
 if len(prefix)!=100 or rows[:100]!=prefix or smoke['runtime_sha256']!=digest(a.prefix):raise ValueError('prefix/input mismatch')
 if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate IDs')
 if any(set(r)!={'id','question'} for r in rows):raise ValueError('runtime fields not allowlisted')
 if smoke.get('status')!='complete' or smoke.get('completed')!=100 or smoke.get('failed_ids'):raise ValueError('smoke100 incomplete')
 evidence=[]
 for r in prefix:
  src=item_path(a.smoke,r['id']);x=read(src)
  if x['id']!=r['id'] or x['question']!=r['question'] or x['arm']!=smoke['arm']:raise ValueError('item identity mismatch')
  evidence.append({'id':r['id'],'sha256':digest(src)})
 if copy:
  target=a.output;target.resolve().relative_to(OUTPUT.resolve())
  if target.exists():raise ValueError('copy target exists')
  (target/'items').mkdir(parents=True)
  for r,e in zip(prefix,evidence,strict=True):
   dest=item_path(target,r['id']);shutil.copy2(item_path(a.smoke,r['id']),dest)
   if digest(dest)!=e['sha256']:raise ValueError('copy hash mismatch')
  atomic(target/'reuse-manifest.json',{'schema':'prefix-copy-v1','items':evidence,'smoke_manifest_sha256':digest(a.smoke/'run-manifest.json'),'full_runtime_sha256':digest(a.full_runtime),'reused':100,'source_preserved':True})
 print(json.dumps({'compatible':True,'copy':copy,'reused':100,'full_count':len(rows)}))

def main():
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
 pr=sub.add_parser('prepare');pr.add_argument('--source',type=Path,required=True);pr.add_argument('--prefix',type=Path,required=True);pr.add_argument('--output',type=Path,required=True);pr.set_defaults(fn=prepare)
 for cmd in ('verify','copy'):
  q=sub.add_parser(cmd);q.add_argument('--smoke',type=Path,required=True);q.add_argument('--prefix',type=Path,required=True);q.add_argument('--full-runtime',type=Path,required=True);q.add_argument('--full-manifest',type=Path,required=True)
  if cmd=='copy':q.add_argument('--output',type=Path,required=True)
  q.set_defaults(fn=lambda a,c=(cmd=='copy'):audit(a,c))
 a=p.parse_args();a.fn(a)
if __name__=='__main__':main()
