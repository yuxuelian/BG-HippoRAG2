#!/usr/bin/env python3
"""Measure complete retrieval->filter->QA arms; never substitute replay latency.

Uses unchanged runtime runner, isolated per-arm outputs and fresh QA caches.
No new dataset/index is built. Cold/warm refers ONLY to the SEF service's initial
loaded state, not the LLM/embedding/reranker or OS caches. Never resets a service.
"""
import argparse,json,os,subprocess,time
from pathlib import Path
import requests,yaml
from offline_analysis_common import ROOT,DATASETS


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--limit',type=int,choices=(1,10,100,1000),default=1)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=5)
    p.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml')
    p.add_argument('--module-config',type=Path,default=ROOT/'experiment/shared/common_config/dcfrag_modules.yaml')
    p.add_argument('--sef-state',choices=('as-is','cold','warm'),default='as-is');p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1:raise ValueError('Invalid workers')
    print(json.dumps({'dataset':a.dataset,'limit_per_arm':a.limit,'arms':4,'planned_qa_calls':4*a.limit,'workers':a.workers,'scope':'full live pipeline; independent retrieval, not strict same-snapshot SEF quality attribution','sef_state':a.sef_state},indent=2))
    if not a.execute:return
    if a.output.exists():raise FileExistsError('Choose a fresh benchmark directory; cached results cannot measure fresh wall time')
    a.output.mkdir(parents=True);base=yaml.safe_load(a.module_config.read_text());env=dict(os.environ,PYTHONPATH=str(ROOT/'src'))
    interpreter='/home/kaibo/miniconda3/envs/dcf-rag/bin/python';runner=Path(__file__).with_name('run_end_to_end_full.py');scorer=Path(__file__).with_name('score_end_to_end_full.py');records=[]
    for arm,dcd,sef in [('native20',False,False),('native20-sef',False,True),('dcd-all',True,False),('dcd-sef',True,True)]:
        cfg=json.loads(json.dumps(base));cfg['modules']['dcd']['enabled']=dcd;cfg['modules']['sef']['enabled']=sef
        before=None
        if sef:
            resp=requests.get(cfg['modules']['sef']['endpoint'].rstrip('/')+'/status',timeout=10);resp.raise_for_status();before=resp.json()
            if before['checkpoint']!=cfg['modules']['sef']['checkpoint']:raise ValueError('Wrong checkpoint')
            if a.sef_state=='cold' and before['loaded']:raise ValueError('Cold test requires an isolated unloaded service; never unload another job')
            if a.sef_state=='warm' and not before['loaded']:raise ValueError('Warm test requires explicit service warm-up before benchmark')
        path=a.output/arm/a.dataset;path.mkdir(parents=True);cp=path/'modules.yaml';cp.write_text(yaml.safe_dump(cfg))
        cmd=[interpreter,str(runner),'--dataset',a.dataset,'--limit',str(a.limit),'--workers',str(a.workers),'--output-dir',str(path),'--config',str(a.config),'--module-config',str(cp),'--max-query-retries','0']
        tick=time.perf_counter()
        with (path/'run.log').open('w') as log:r=subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        wall=time.perf_counter()-tick;files=list((path/'results').glob('*.json'));success=[json.loads(f.read_text()) for f in files]
        after=None
        if sef:
            resp=requests.get(cfg['modules']['sef']['endpoint'].rstrip('/')+'/status',timeout=10);resp.raise_for_status();after=resp.json()
        # Only actual successful unique records contribute; failed runs remain failures.
        records.append({'arm':arm,'wall_seconds_including_process_index_init':wall,'successful_items':len(success),'failed_items':len(list((path/'failed').glob('*.json'))),'returncode':r.returncode,
                        'throughput_per_second':len(success)/wall,'service_before':before,'service_after':after,'runtime_root':str(path.resolve()),'qa_cache_hit_items':sum(bool(x.get('qa',{}).get('cache_hit')) for x in success)})
        (a.output/'benchmark.json').write_text(json.dumps({'records':records,'scope':'end-to-end measured wall includes process/index init; service counters may include unrelated clients','cold_scope':'SEF initial loaded state only; no automatic service reset','quality_comparability':'Independent retrieval may vary; use paired snapshots for quality attribution separately'},indent=2))
        if len(success)==a.limit and r.returncode==0:
            with (path/'score.log').open('w') as log:subprocess.run([interpreter,str(scorer),'--dataset',a.dataset,'--run-dir',str(path)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    print(a.output/'benchmark.json')
if __name__=='__main__':main()
