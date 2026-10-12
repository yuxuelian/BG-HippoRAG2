#!/usr/bin/env python3
"""Independent Dense/Random-SEF same-candidate evaluation; plan-only by default.

Services must already be running, each selection must pass fixed0.2 guards.
Never launches training, replaces a shared service or modifies previous runs.
"""
import argparse,json,os,subprocess,sys
from pathlib import Path
from run import OWNER,ROOT,owned_output,atomic


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source-root',type=Path,required=True,help='Completed main full root')
    p.add_argument('--dense-selection',type=Path,required=True)
    p.add_argument('--random-selection',type=Path,required=True)
    p.add_argument('--dense-endpoint',default='http://127.0.0.1:12003')
    p.add_argument('--random-endpoint',default='http://127.0.0.1:12004')
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--limit',type=int,choices=(1,10,100,1000),default=1)
    p.add_argument('--workers',type=int,default=3)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--authorized-full',action='store_true')
    p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1:raise ValueError('Invalid workers')
    output=owned_output(a.output,[a.source_root])
    print(json.dumps({'datasets':3,'families':['native','dcd'],'models':['dense','random'],
          'limit_per_arm':a.limit,'planned_qa_calls_max':12*a.limit,'workers':a.workers,
          'training_calls':0,'retrieval_calls':0,'new_sef_requests':'sum of selected source candidate counts x2',
          'note':'all arms are new same-generation-config comparisons, not historical QA mixing'},indent=2))
    if not a.execute:return
    if a.limit==1000 and not a.authorized_full:raise ValueError('Full requires audited gates and authorization')
    # Cheap selection preflight BEFORE any model calls.
    for path in (a.dense_selection,a.random_selection):
        sel=json.loads(path.read_text())
        if sel['status']!='eligible_for_smoke' or sel['threshold']!=.2:raise ValueError('Selection not eligible at fixed0.2')
    output.mkdir(parents=True,exist_ok=True)
    cfg=output/'common.yaml'
    if cfg.exists() and cfg.read_bytes()!=a.config.read_bytes():raise ValueError('Changed config')
    if not cfg.exists():cfg.write_bytes(a.config.read_bytes())
    state={'status':'running','completed':[],'failed':[],'limit':a.limit,'workers':a.workers}
    env=dict(os.environ,PYTHONPATH=str(ROOT/'src'))
    def call(args,log):
        with log.open('a') as f:return subprocess.run([sys.executable,*map(str,args)],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
    for ds in ('hotpotqa','two_wiki','musique'):
        for family,source in [('native','native20'),('dcd','dcd-all')]:
            for name,selection,endpoint in [('dense',a.dense_selection,a.dense_endpoint),('random',a.random_selection,a.random_endpoint)]:
                filtered=output/'filter'/f'{family}-{name}'/ds
                run=output/'qa'/f'{family}-{name}'/ds
                log=output/f'{ds}-{family}-{name}.log'
                rc=call([OWNER/'filter_model_control.py','--dataset',ds,'--family',family,'--source-dir',a.source_root/'full'/source/ds,
                         '--selection',selection,'--endpoint',endpoint,'--limit',a.limit,'--workers',a.workers,'--output',filtered,'--execute'],log)
                if rc==0:rc=call([OWNER/'run.py','--dataset',ds,'--family',family,'--mode','sef','--source-dir',a.source_root/'full'/source/ds,
                         '--sef-dir',filtered,'--config',cfg,'--limit',a.limit,'--workers',a.workers,'--output',run,'--execute'],log)
                if rc==0:rc=call([OWNER/'score.py','--dataset',ds,'--run-dir',run],log)
                state['failed' if rc else 'completed'].append({'dataset':ds,'family':family,'model':name,'returncode':rc,'run':str(run)})
                atomic(output/'queue.json',state)
            before=output/'qa'/f'{family}-random'/ds;after=output/'qa'/f'{family}-dense'/ds
            report=output/'reports'/f'{ds}-{family}.json'
            if not report.exists() and all((d/'offline-metrics.json').exists() for d in (before,after)):
                rc=call([OWNER/'summarize_model_ablation.py','--random-dir',before,'--dense-dir',after,'--output',report],output/'summary.log')
                if rc:state['failed'].append({'dataset':ds,'family':family,'stage':'summary','returncode':rc})
    state['status']='complete' if not state['failed'] else 'partial_failure';atomic(output/'queue.json',state)


if __name__=='__main__':main()
