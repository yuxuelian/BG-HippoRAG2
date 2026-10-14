#!/usr/bin/env python3
"""Fixed Random checkpoint on Dense dev negatives; HTTP-only classifier client."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib,json
from pathlib import Path
import requests

OWNER=Path(__file__).resolve().parents[1]
ROOT=OWNER.parents[2]
CHECKPOINT=ROOT/'SEF/outputs/modernbert_base_weight1/random/modernbert-base-v4-random-negatives-recall-seed42-weight1-b16a8/checkpoint-step-00001742'
DATA=ROOT/'SEF/dataset/versions/v4/pairs/validation.jsonl'
THRESHOLD=.569


def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)


def main():
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int,choices=(1,10,100,3000),required=True);a=p.parse_args()
    rows=[json.loads(l) for l in DATA.read_text().splitlines() if l.strip()]
    rows=[r for r in rows if r['label']==0][:a.limit]
    if len(rows)!=a.limit:raise ValueError('Wrong negative count')
    status=requests.get('http://127.0.0.1:12005/status',timeout=10);status.raise_for_status()
    if status.json()['checkpoint']!=str(CHECKPOINT):raise ValueError('Wrong checkpoint')
    fp=hashlib.sha256(json.dumps({'checkpoint':str(CHECKPOINT),'data_sha256':hashlib.sha256(DATA.read_bytes()).hexdigest(),
                                 'threshold':THRESHOLD},sort_keys=True).encode()).hexdigest()
    atomic(OWNER/'results/contract.json',{'fingerprint':fp,'checkpoint':str(CHECKPOINT),'data':str(DATA),'threshold':THRESHOLD,
                                        'sample':'Dense validation negatives only; no threshold retuning, no QA'})
    def one(row):
        key=hashlib.sha256(row['pair_id'].encode()).hexdigest();path=OWNER/'results/items'/f'{key}.json'
        if path.exists():
            d=json.loads(path.read_text())
            if d.get('status')=='success' and d['fingerprint']==fp:return d
            raise ValueError('Invalid reusable item')
        # Label is not sent to the service; input only is scored.
        r=requests.post('http://127.0.0.1:12005/score',json={'candidate_id':row['pair_id'],'input_text':row['input_text'],'timeout_seconds':90},timeout=95)
        r.raise_for_status();d=r.json()
        if d['candidate_id']!=row['pair_id'] or d['model_checkpoint']!=str(CHECKPOINT):raise ValueError('Response identity mismatch')
        score=float(d['probability'])
        if not 0<=score<=1:raise ValueError('Invalid score')
        result={'status':'success','fingerprint':fp,'pair_id':row['pair_id'],'dataset':row['dataset'],
                'score':score,'deleted':score<THRESHOLD,'input_tokens':row['input_tokens']}
        atomic(path,result);return result
    out=[]
    with ThreadPoolExecutor(max_workers=5) as executor:
        for i in range(0,len(rows),5):out.extend(executor.map(one,rows[i:i+5]))
    groups={}
    for ds in ('hotpotqa','two_wiki','musique'):
        sub=[r for r in out if r['dataset']==ds]
        if sub:groups[ds]={'n':len(sub),'deleted':sum(r['deleted'] for r in sub),'deletion_rate':sum(r['deleted'] for r in sub)/len(sub)}
    report={'n':len(out),'deleted':sum(r['deleted'] for r in out),'deletion_rate':sum(r['deleted'] for r in out)/len(out),
            'per_dataset':groups,'threshold':THRESHOLD,'checkpoint':str(CHECKPOINT),'failed':0,'duplicates':0,
            'no_qa_calls':True,'no_dcd_calls':True,'test_set_used':False,
            'caveat':'non-gold weak-negative deletion, not independently annotated semantic irrelevance'}
    atomic(OWNER/'results'/f'summary-{a.limit}.json',report);print(json.dumps(report,indent=2))


if __name__=='__main__':main()
