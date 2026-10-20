import importlib.util
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('dense_egr_design',ROOT/'experiment/experiment_script/dense-egr/common.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def test_design_switches_and_paths():
 p=m.plan();assert len(p['arms'])==4 and p['native_initial_k']==5
 assert p['arms']['egr']=={'dense_enabled':False,'egr_enabled':True}
 assert str(m.OUTPUT).endswith('/experiment/experiment_results/dense-egr')
 assert str(m.SHARED).endswith('/experiment/shared')
def test_numbered_scripts_exist():
 files=sorted((ROOT/'experiment/experiment_script/dense-egr').glob('[0-9][0-9]_*.py'))
 prefixes=[p.name[:2] for p in files]
 assert prefixes[:9]==[f'{i:02d}' for i in range(1,10)]
 assert prefixes[9:] in ([],['10'])
