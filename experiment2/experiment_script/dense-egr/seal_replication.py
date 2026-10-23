"""Copy validated results to a new immutable archive, preserving original outputs."""
import hashlib,json,os,shutil
from pathlib import Path
from common import ROOT,SHARED,OUTPUT,atomic
from audit_replication import RUN,DS

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def copytree(src,dst):
 shutil.copytree(src,dst,ignore=shutil.ignore_patterns('llm-cache','llm_cache','__pycache__','*.lock','*.tmp'))
 for p in src.rglob('*'):
  if p.is_file() and (dst/p.relative_to(src)).is_file():assert sha(p)==sha(dst/p.relative_to(src))

def main():
 audit=json.loads((OUTPUT/RUN/'final-audit.json').read_text())
 assert all('dense-source-control' in audit['datasets'][d]['conditions'] for d in DS),'paper Dense control incomplete'
 target=ROOT/'experiment2/sealed/full1000-three-datasets-v1'
 if target.exists():
  # Preserve prior incomplete audit archive without modifying any sealed bytes.
  prior=target.with_name(target.name+'-superseded-before-final-audit')
  assert not prior.exists(),'prior archive already exists'
  target.rename(prior)
 stage=target.with_name(target.name+'.staging');assert not stage.exists(),'inspect existing staging before reuse'
 stage.mkdir(parents=True)
 relocations=[]
 for ds in DS:
  dest=stage/ds;dest.mkdir()
  copytree(OUTPUT/RUN/ds,dest/'runs')
  copytree(OUTPUT/RUN/'paired'/ds,dest/'paired')
  copytree(OUTPUT/RUN/'prepared'/ds,dest/'prepared')
  for v in ('k1','k5','b1','b3'):copytree(OUTPUT/(RUN+'-'+v)/ds/'egr',dest/'runs'/v)
  shutil.copy2(SHARED/'00_1000_query'/f'{ds}.official_gold_evidence.jsonl',dest/'gold-evaluation-only.jsonl')
  shutil.copy2(SHARED/'00_1000_query'/f'{ds}.jsonl',dest/'cached-source-offline.jsonl')
  copytree(OUTPUT/'shared-decomposition'/ds,dest/'decomposition-requests')
  shutil.copy2(OUTPUT.parent/'index-build-cost/index-build/build-cost-v1'/ds/'build_cost.json',dest/'build_cost.json')
  shutil.copy2(SHARED/'02_indexs'/ds/'SEALED.json',dest/'index-seal-reference.json')
  relocations.append({'dataset':ds,'runtime_source':str((OUTPUT/RUN/ds).resolve()),'archive':str((target/ds/'runs').resolve())})
 for ds in DS:
  copytree(OUTPUT/RUN/('dense-source-control' if ds=='hotpotqa' else 'dense-source-control-'+ds),stage/ds/'dense-source-control')
 shutil.copy2(OUTPUT/RUN/'final-audit.json',stage/'final-audit.json');shutil.copy2(OUTPUT/RUN/'tables.json',stage/'tables.json')
 copytree(OUTPUT/'site-manifests',stage/'site-manifests')
 script=Path(__file__).parent
 (stage/'scripts').mkdir()
 for p in script.iterdir():
  if p.suffix in ('.py','.sh','.md'):shutil.copy2(p,stage/'scripts'/p.name)
 atomic(stage/'relocation.json',relocations)
 (stage/'README.md').write_text('Seed42 replication. Three datasets, 1000 questions each; 12 full conditions plus frozen evidence pairing, and HotpotQA shared Dense source control. Original run roots preserved (copy, not move). Gold sidecars/cached source files are offline-only. No credentials/config .env or model caches archived. See final-audit.json for metrics and comparability limitations; no unconditional claim of dataset independence.\n')
 files=[]
 for p in sorted(stage.rglob('*')):
  assert not p.is_symlink()
  if p.is_file():files.append({'path':str(p.relative_to(stage)),'bytes':p.stat().st_size,'sha256':sha(p)})
 atomic(stage/'SEALED.json',{'schema':'seed42-full1000-archive-v1','datasets':list(DS),'files':files,'rule':'immutable; no writes in place'})
 for f in files:assert sha(stage/f['path'])==f['sha256']
 stage.rename(target)
 for p in target.rglob('*'):p.chmod(0o555 if p.is_dir() else 0o444)
 target.chmod(0o555)
 print(target,len(files),flush=True)

if __name__=='__main__':main()
