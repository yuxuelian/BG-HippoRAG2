"""Serial remaining conditions: one dataset-local process, ten workers, smoke1/full."""
import json,subprocess,sys
from pathlib import Path
from common import ROOT,OUTPUT,atomic

RUN='seed42-replication-v1'
SCRIPT=Path(__file__).resolve().parent


def execute(cfg, name, arm, ds):
    manifest=OUTPUT/'site-manifests'/name/f'{ds}.json'
    if not manifest.exists():atomic(manifest,cfg)
    else:assert json.loads(manifest.read_text())==cfg
    approval=json.loads((OUTPUT/RUN/'prepared'/ds/'approval.json').read_text())
    if arm not in approval['arms']:approval['arms'].append(arm)
    ap=OUTPUT/name/'prepared'/ds/'approval.json';atomic(ap,approval)
    for stage in ('smoke-1','full'):
        out=OUTPUT/name/ds/arm/stage
        state=out/'run-manifest.json'
        if state.exists():
            old=json.loads(state.read_text())
            if old.get('status')=='complete':
                print(f'SKIP complete {name} {ds} {arm} {stage}',flush=True)
                continue
        command=[sys.executable,str(SCRIPT/'runtime.py'),'--manifest',str(manifest),
                 '--arm',arm,'--stage',stage,'--run-id',name]
        if stage=='full':command+=['--direct-full','--approval',str(ap)]
        print('START',ds,arm,name,stage,flush=True)
        subprocess.run(command,cwd=ROOT,check=True)
    subprocess.run([sys.executable,str(SCRIPT/'score_generic.py'),'--run',str(OUTPUT/name/ds/arm/'full'),
        '--gold',str(ROOT/'experiment2/shared/00_1000_query'/f'{ds}.official_gold_evidence.jsonl'),
        '--name',name,'--count','1000'],cwd=ROOT,check=True)


def main():
    # Arms strictly serial, datasets within each arm strictly serial as well.
    for arm in ('native5','dense','egr','full-chain','egr-no-retrieval','native10','native-matched'):
        for ds in ('hotpotqa','two_wiki','musique'):
            cfg=json.loads((OUTPUT/'site-manifests'/RUN/f'{ds}.json').read_text())
            execute(cfg,RUN,arm,ds)
    for variant,knobs in [('k1',{'bridge_top_k':1}),('k5',{'bridge_top_k':5}),
                          ('b1',{'budget_offset':1}),('b3',{'budget_offset':3})]:
        name=f'{RUN}-{variant}'
        for ds in ('hotpotqa','two_wiki','musique'):
            cfg=json.loads((OUTPUT/'site-manifests'/RUN/f'{ds}.json').read_text())
            cfg.update(knobs)
            cfg['variant']=knobs
            # Knobs define a new condition; no cross-condition success reuse.
            import hashlib
            cfg['comparability_key']=hashlib.sha256((cfg['comparability_key']+json.dumps(knobs,sort_keys=True)).encode()).hexdigest()
            execute(cfg,name,'egr',ds)


if __name__=='__main__':main()
