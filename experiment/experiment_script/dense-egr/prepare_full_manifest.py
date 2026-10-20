"""Prepare, but do not execute, a full-run site manifest from audited Smoke-100.

The full runtime must be id/question-only and preserve the exact first-100
ordered prefix. A full manifest receives a new runtime/comparability key while
keeping all model, index, prompt, and budget fields unchanged.
"""
import argparse,hashlib,json,subprocess
from pathlib import Path
from common import OUTPUT,atomic

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--smoke-manifest',type=Path,required=True);p.add_argument('--full-runtime',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 smoke=json.loads(a.smoke_manifest.read_text());rows=[json.loads(l) for l in a.full_runtime.read_text().splitlines() if l.strip()]
 if len(rows)<=100 or len({r['id'] for r in rows})!=len(rows) or any(set(r)!={'id','question'} for r in rows):raise ValueError('full runtime must be >100 unique question-only rows')
 prefix=[json.loads(l) for l in Path(smoke['runtime']).read_text().splitlines() if l.strip()]
 if rows[:100]!=prefix:raise ValueError('full runtime does not preserve exact smoke-100 prefix')
 repo=Path(__file__).resolve().parents[3];src_tree=subprocess.check_output(['git','rev-parse','HEAD:src'],cwd=repo,text=True).strip()
 if smoke.get('src_tree') and smoke['src_tree']!=src_tree:raise ValueError('src tree differs from smoke source')
 d=dict(smoke);d['runtime']=str(a.full_runtime.resolve());d['runtime_sha256']=sha(a.full_runtime);d['source_commit']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip();d['src_tree']=src_tree
 d['comparability_key']=hashlib.sha256((smoke['comparability_key']+'|full|'+d['runtime_sha256']).encode()).hexdigest();d['stage_prepared']='full';d['smoke_prefix_sha256']=sha(smoke['runtime']);d['full_count']=len(rows);d['gold_exposed_to_models']=False
 a.output.resolve().relative_to(OUTPUT.resolve())
 if a.output.exists():raise ValueError('output exists')
 atomic(a.output,d);print(json.dumps({'full_count':len(rows),'runtime_sha256':d['runtime_sha256'],'prefix_verified':True,'model':d['model_identity']},indent=2))
if __name__=='__main__':main()
