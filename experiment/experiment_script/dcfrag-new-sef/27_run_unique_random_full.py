#!/usr/bin/env python3
"""Only six unfinished Random-SEF full arms; no Dense/reference regeneration."""
import argparse,datetime,json,os,subprocess,time
from pathlib import Path
import requests
from budget_control_runtime import ROOT,OWNER,SCRIPTS,owned_output,atomic


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--workers',type=int,default=3)
    p.add_argument('--execute',action='store_true');a=p.parse_args()
    source=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1'
    reuse=OWNER/'results/random-sef-acceptance-v1/smoke-1'
    reference=OWNER/'results/full-budget-v1'
    selection=ROOT/'SEF/outputs/bert_base/random/bert-base-uncased-v3-random-negatives-recall-seed42/deployment-fixed02.json'
    out=owned_output(a.output,[source,reuse,reference])
    if a.workers<1:raise ValueError('Invalid workers')
    print(json.dumps({'unique_unfinished_configs':['native-random','dcd-random'],'datasets':3,'full_items':6000,
        'reusable_smoke1_items':6,'planned_new_qa_calls':5994,'dense_qa_calls':0,'no_retrieval':True,'workers':a.workers}))
    if not a.execute:return
    sel=json.loads(selection.read_text())
    if sel['status']!='eligible_for_smoke' or sel['threshold']!=.2:raise ValueError('Unsafe selection')
    # Selection reports are immutable history; resolve the named checkpoint in
    # the current classified model directory rather than using their old path.
    checkpoint=str(selection.parent/Path(sel['selected']['checkpoint']).name)
    if not (Path(checkpoint)/'model.safetensors').is_file():raise FileNotFoundError(checkpoint)
    out.mkdir(parents=True,exist_ok=True)
    cfg=out/'common.yaml';original=source/'configs/common.yaml'
    if cfg.exists() and cfg.read_bytes()!=original.read_bytes():raise ValueError('Changed QA config')
    if not cfg.exists():cfg.write_bytes(original.read_bytes())
    atomic(out/'authorization.json',{'instruction':'只对还未完成非重复的实验启动full实验','authorization':'human_authorized_gate_skip',
        'scope':'6Random-SEF arms, canonical1000, no Dense regeneration','skipped_gates':['smoke10','smoke100'],
        'prior_smoke1':'12arms complete; only6Random items reused','known_quality':'no smoke10/100 quality audit; full diagnostic, not promotion',
        'comparison_caveat':'Existing Dense results from earlier QA deployment/batch; model name not revision proof',
        'timestamp':datetime.datetime.now().astimezone().isoformat()})
    py='/home/kaibo/miniconda3/envs/dcf-rag/bin/python';ft='/home/kaibo/miniconda3/envs/flagembedding/bin/python'
    state={'status':'running','completed':[],'failed':[],'workers':a.workers,'unique_config_count':2}
    def call(cmd,log):
        with log.open('a') as f:return subprocess.run([py,*map(str,cmd)],cwd=ROOT,env=dict(os.environ,PYTHONPATH=str(ROOT/'src')),stdout=f,stderr=subprocess.STDOUT).returncode
    for ds in ('hotpotqa','two_wiki','musique'):
        for family,arm in [('native','native20'),('dcd','dcd-all')]:
            key=f'{family}-random/{ds}';state['current']=key;atomic(out/'queue.json',state)
            filtered=out/'filter'/f'{family}-random'/ds;qa=out/'full'/f'{family}-random'/ds;log=out/f'{ds}-{family}.log'
            try:
                # Verify already-completed Dense reference instead of generating again.
                dense=reference/'full'/f'{family}-sef'/ds
                if not (dense/'closed.json').exists() or len(list((dense/'results').glob('*.json')))!=1000:
                    raise ValueError('Dense reference incomplete; no silent rerun')
                url='http://127.0.0.1:12004'
                try:
                    resp=requests.get(url+'/status',timeout=3);resp.raise_for_status()
                    if resp.json()['checkpoint']!=checkpoint:raise ValueError('Wrong Random service checkpoint')
                except requests.ConnectionError:
                    with (out/'random-service.log').open('a') as f:
                        proc=subprocess.Popen([ft,str(ROOT/'SEF/ft_script/bert_base/08_inference_service.py'),'--checkpoint',checkpoint,'--port','12004','--device','cuda:0'],cwd=ROOT,env=dict(os.environ,CUDA_VISIBLE_DEVICES='1'),stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
                    for _ in range(90):
                        if proc.poll() is not None:raise RuntimeError('Random service startup failed')
                        try:
                            if requests.get(url+'/status',timeout=3).json()['checkpoint']==checkpoint:break
                        except requests.RequestException:pass
                        time.sleep(1)
                    else:raise RuntimeError('Random service not ready')
                rc=call([SCRIPTS/'25_filter_sef_model_control.py','--dataset',ds,'--family',family,'--source-dir',source/'full'/arm/ds,
                    '--selection',selection,'--endpoint',url,'--limit',1000,'--workers',a.workers,'--output',filtered,'--execute'],log)
                if rc:raise RuntimeError('Filtering failed, preserve completed items')
                command=[SCRIPTS/'21_run_budget_control.py','--dataset',ds,'--family',family,'--mode','sef','--source-dir',source/'full'/arm/ds,
                    '--sef-dir',filtered,'--config',cfg,'--limit',1000,'--workers',a.workers,'--output',qa,
                    '--reuse-dir',reuse/'qa'/f'{family}-random'/ds,'--execute']
                rc=call(command,log)
                if rc:rc=call(command,log) # one bounded recovery of missing items only
                if rc:raise RuntimeError('QA incomplete after bounded recovery')
                rc=call([SCRIPTS/'22_score_budget_control.py','--dataset',ds,'--run-dir',qa],log)
                if rc:raise RuntimeError('Scoring failed')
                state['completed'].append(key)
                atomic(qa/'reference-link.json',{'dense_reference':str(dense),'reuse_reason':'same method already completed; do not regenerate',
                    'strict_generation_comparability':'not established: historical deployment/batch; separately report this limitation'})
                with (OWNER/'metrics-register.md').open('a') as f:f.write(f'\n| {datetime.datetime.now().astimezone().isoformat()} | {key} | full | 1000/1000 | {qa}/offline-metrics.json | human_authorized_gate_skip; Random step4760 tau.2 | complete; Dense reference read-only |\n')
            except Exception as e:state['failed'].append({'arm':key,'error':repr(e),'log':str(log)})
            atomic(out/'queue.json',state)
    state['status']='complete_needs_audit' if not state['failed'] else 'partial_failure';atomic(out/'queue.json',state)


if __name__=='__main__':main()
