#!/usr/bin/env python3
"""SEF HTTP warm-service benchmark on frozen candidate snapshots, no QA/model weights.

Default dry plan. Timings are HTTP filtering only, not end-to-end RAG latency.
Server warm-up is explicit; this script cannot claim cold-load performance.
"""
import argparse,json,time,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
from offline_analysis_common import read_results,load_jsonl,ROOT,mean


def main():
    p=argparse.ArgumentParser();p.add_argument('--snapshot-dir',type=Path,required=True);p.add_argument('--endpoint',default='http://127.0.0.1:12003');p.add_argument('--checkpoint',required=True)
    p.add_argument('--workers',type=int,default=10);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1:raise ValueError('Invalid workers')
    rows,contract=read_results(a.snapshot_dir);contexts={}
    for row in load_jsonl(ROOT/'experiment/shared/01_corpora'/contract['dataset']/'corpus.jsonl'):
        text=row['content'];contexts['chunk-'+hashlib.md5(text.encode()).hexdigest()]=text
    import pyarrow.parquet as pq
    missing={k for r in rows for k in r['merged_passage_keys'] if k not in contexts}
    if missing:
        for shard in sorted((Path(contract['index_root'])/'chunk_embeddings').glob('*.parquet')):
            for row in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
                if row['hash_id'] in missing:contexts[row['hash_id']]=row['content']
    requests_plan=[]
    for row in rows:
        for i,key in enumerate(row['merged_passage_keys']):
            if key not in contexts:raise ValueError('Missing exact snapshot text')
            requests_plan.append({'candidate_id':f'bench:{row["query_id"]}:{i}:{key}','input_text':f'<question>{row["question"]}</question><context>{contexts[key]}</context>'})
    print(json.dumps({'requests':len(requests_plan),'workers':a.workers,'endpoint':a.endpoint,'scope':'warm HTTP SEF scoring only; QA calls0'},indent=2),flush=True)
    if not a.execute:return
    if a.output.exists():raise FileExistsError('Refusing to overwrite benchmark output')
    url=a.endpoint.rstrip('/');status=requests.get(url+'/status',timeout=10);status.raise_for_status();before=status.json()
    if before.get('checkpoint')!=a.checkpoint:raise ValueError('SEF checkpoint identity mismatch')
    def one(payload):
        tick=time.perf_counter();r=requests.post(url+'/score',json={**payload,'timeout_seconds':60},timeout=65);r.raise_for_status();response=r.json()
        if response.get('candidate_id')!=payload['candidate_id'] or response.get('model_checkpoint')!=a.checkpoint or 'probability' not in response:raise ValueError('SEF response identity mismatch')
        return {'candidate_id':payload['candidate_id'],'seconds':time.perf_counter()-tick,'probability':response['probability']}
    # One explicit warm-up excluded from measured throughput, included in call accounting.
    warm=one({**requests_plan[0],'candidate_id':'warmup:'+requests_plan[0]['candidate_id']})
    started=time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.workers) as pool:results=list(pool.map(one,requests_plan))
    wall=time.perf_counter()-started;after=requests.get(url+'/status',timeout=10).json();values=sorted(x['seconds'] for x in results)
    summary={'requests':len(results),'warmup_requests':1,'workers':a.workers,'wall_seconds':wall,'requests_per_second':len(results)/wall,
             'mean_http_seconds':mean(values),'p50_http_seconds':values[len(values)//2],'p95_http_seconds':values[min(len(values)-1,int(len(values)*.95))],
             'service_before':before,'service_after':after,'observed_batch_counter_delta':after.get('batches',0)-before.get('batches',0),'warmup':warm,
             'scope':'Warm HTTP scoring including client queueing/transport; not cold-load, not QA, not end-to-end speedup. Service batch counters may include unrelated clients.'}
    a.output.mkdir(parents=True);(a.output/'summary.json').write_text(json.dumps(summary,indent=2));(a.output/'requests.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in results))
if __name__=='__main__':main()
