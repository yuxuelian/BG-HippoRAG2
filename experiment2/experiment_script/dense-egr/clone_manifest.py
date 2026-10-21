"""Clone a V4 site manifest with explicit experimental knobs (no secrets)."""
import argparse,json,hashlib,subprocess
from pathlib import Path
from common import OUTPUT,atomic
ap=argparse.ArgumentParser();ap.add_argument('--base',type=Path,required=True);ap.add_argument('--name',required=True);ap.add_argument('--bridge-top-k',type=int);ap.add_argument('--budget-offset',type=int);a=ap.parse_args()
d=json.loads(a.base.read_text())
if a.bridge_top_k is not None:d['bridge_top_k']=a.bridge_top_k
if a.budget_offset is not None:d['budget_offset']=a.budget_offset
d['source_commit']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=Path(__file__).resolve().parents[3],text=True).strip()
d['src_tree']=subprocess.check_output(['git','rev-parse','HEAD:src'],cwd=Path(__file__).resolve().parents[3],text=True).strip()
d['baseline_snapshot']=str(OUTPUT/'smoke100-v4-20261019'/d['dataset']/'native5'/'smoke-100'/'run-manifest.json')
d['variant']={'bridge_top_k':d.get('bridge_top_k',3),'budget_offset':d.get('budget_offset',2)}
out=OUTPUT/'site-manifests'/a.name/(d['dataset']+'.json');assert not out.exists();atomic(out,d);print(out)
