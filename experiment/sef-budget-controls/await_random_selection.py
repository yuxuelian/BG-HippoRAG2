#!/usr/bin/env python3
"""Wait for training selection, start owned lazy services, run smoke1 only."""
import json,os,subprocess,time
from pathlib import Path
import requests
from run import ROOT,OWNER,atomic


def main():
    out=OWNER/'results/random-sef-acceptance-v1'
    random=ROOT/'SEF/outputs/bert-base-uncased-v3-random-negatives-recall-seed42'
    py='/home/kaibo/miniconda3/envs/dcf-rag/bin/python'
    ft='/home/kaibo/miniconda3/envs/flagembedding/bin/python'
    def state(stage,**kw):atomic(out/'orchestration.json',{'stage':stage,'updated_at':time.time(),**kw})
    state('waiting_for_checkpoint_selection')
    while not (random/'deployment-fixed02.json').exists():
        status=ROOT/'SEF/outputs/random-control-training-supervisor-v1/status.json'
        if status.exists() and json.loads(status.read_text())['stage'] in ('training_failed','selection_held'):
            state('held_training_or_selection');return
        time.sleep(30)
    chosen=json.loads((random/'deployment-fixed02.json').read_text())
    if chosen['status']!='eligible_for_smoke':state('held_no_feasible_checkpoint');return
    owned=[]
    for name,port,selection in [('dense',12003,json.loads((out/'dense-selection.json').read_text())),('random',12004,chosen)]:
        checkpoint=selection['selected']['checkpoint'];url=f'http://127.0.0.1:{port}'
        try:
            response=requests.get(url+'/status',timeout=3);response.raise_for_status()
            if response.json()['checkpoint']!=checkpoint:raise ValueError('Existing service checkpoint mismatch')
        except requests.ConnectionError:
            with (out/f'{name}-service.log').open('a') as log:
                proc=subprocess.Popen([ft,str(ROOT/'SEF/ft_script/sef_inference_service.py'),'--checkpoint',checkpoint,'--port',str(port),'--device','cuda:0'],cwd=ROOT,env=dict(os.environ,CUDA_VISIBLE_DEVICES='1'),stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            owned.append({'name':name,'pid':proc.pid,'port':port,'checkpoint':checkpoint})
            for _ in range(90):
                if proc.poll() is not None:raise RuntimeError('SEF service exited before readiness')
                try:
                    if requests.get(url+'/status',timeout=3).json()['checkpoint']==checkpoint:break
                except requests.RequestException:pass
                time.sleep(1)
            else:raise RuntimeError('Service readiness failed')
    state('smoke1_running',random_checkpoint=chosen['selected']['checkpoint'],owned_services=owned)
    source=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1'
    command=[py,str(OWNER/'run_negative_strategy_ablation.py'),'--source-root',str(source),'--dense-selection',str(out/'dense-selection.json'),
             '--random-selection',str(random/'deployment-fixed02.json'),'--config',str(source/'configs/common.yaml'),'--limit','1','--workers','3',
             '--output',str(out/'smoke-1'),'--execute']
    with (out/'smoke1.log').open('a') as log:rc=subprocess.run(command,cwd=ROOT,env=dict(os.environ,PYTHONPATH=str(ROOT/'src')),stdout=log,stderr=subprocess.STDOUT).returncode
    state('smoke1_finished_needs_audit' if rc==0 else 'smoke1_failed',returncode=rc,random_checkpoint=chosen['selected']['checkpoint'],owned_services=owned)


if __name__=='__main__':main()
