#!/usr/bin/env python3
"""Score same ordered candidates with independent SEF checkpoint via HTTP only.

Output is a Gold-blind SEF snapshot compatible with run.py --mode sef. No QA,
no index-vector or model loading; source immutable, output experiment-owned.
"""
import argparse,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
from budget_control_runtime import prepare,owned_output,atomic,digest


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True)
    p.add_argument('--family',choices=('native','dcd'),required=True);p.add_argument('--source-dir',type=Path,required=True)
    p.add_argument('--model-family',choices=('dense','random'),default='dense');p.add_argument('--selection',type=Path,required=True);p.add_argument('--endpoint',default=None)
    p.add_argument('--limit',type=int,choices=(1,10,100,1000),default=1);p.add_argument('--workers',type=int,default=5)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1:raise ValueError('Invalid workers')
    from urllib.parse import urlparse
    endpoint=a.endpoint or ('http://127.0.0.1:12003' if a.model_family=='dense' else 'http://127.0.0.1:12004')
    if urlparse(endpoint).hostname not in ('127.0.0.1','localhost','::1'):raise ValueError('Local service only')
    output=owned_output(a.output,[a.source_dir]);sel=json.loads(a.selection.read_text())
    if sel['status']!='eligible_for_gated_runtime_test':raise ValueError('Unsafe deployment selection')
    checkpoint=sel['selected']['checkpoint'];threshold=float(sel['selected']['threshold']);endpoint=a.endpoint or ('http://127.0.0.1:12003' if a.model_family=='dense' else 'http://127.0.0.1:12004');items,contract=prepare(a.source_dir,None,a.dataset,a.family,'all',a.limit)
    import pyarrow.parquet as pq
    needed={k for r in items for k in r['pool']};texts={}
    for shard in (Path(contract['index_root'])/'chunk_embeddings').glob('*.parquet'):
        for row in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
            if row['hash_id'] in needed:texts[row['hash_id']]=row['content']
    if set(texts)!=needed:raise ValueError('Missing candidate text')
    fp=digest({'inputs':items,'texts':texts,'selection':sel,'threshold':threshold})
    print(json.dumps({'items':a.limit,'max_new_sef_requests':sum(len(x['pool']) for x in items),'qa_calls':0,'checkpoint':checkpoint}))
    if not a.execute:return
    status=requests.get(endpoint+'/status',timeout=5);status.raise_for_status()
    service=status.json()
    if Path(service['checkpoint']).resolve()!=Path(checkpoint).resolve():raise ValueError('Wrong independent SEF service')
    if service.get('max_length')!=2048 or service.get('model_type')!='modernbert':raise ValueError('Wrong SEF model/input protocol')
    output.mkdir(parents=True,exist_ok=True)
    cp=output/'run-contract.json'
    if cp.exists() and json.loads(cp.read_text())['control_fingerprint']!=fp:raise ValueError('Incompatible output')
    atomic(cp,{**contract,'limit':a.limit,'control_fingerprint':fp,'checkpoint':checkpoint,'threshold':threshold,'workers':a.workers,'max_length':2048,'tokenizer':'ModernBERT-base'})
    for name in ('results','failed'):(output/name).mkdir(exist_ok=True)
    def one(item):
        qid=item['query_id'];target=output/'results'/f'{qid}.json'
        if target.exists():
            old=json.loads(target.read_text())
            if old.get('control_fingerprint')==fp and old['status']=='completed':return
            raise ValueError('Invalid previous success')
        try:
            scores=[]
            for i,k in enumerate(item['pool']):
                cid=f'{qid}:{i}:{k}';response=requests.post(endpoint+'/score',json={'candidate_id':cid,'input_text':f'<question>{item["question"]}</question><context>{texts[k]}</context>','timeout_seconds':60},timeout=65);response.raise_for_status();s=response.json()
                if s['candidate_id']!=cid or s['model_checkpoint']!=checkpoint:raise ValueError('Score identity mismatch')
                scores.append({'passage_key':k,'probability':s['probability'],'label':int(s['probability']>=threshold)})
            kept=[s['passage_key'] for s in scores if s['label']==1];fallback=not kept
            if not kept:kept=[max(scores,key=lambda s:s['probability'])['passage_key']]
            source=json.loads((a.source_dir/'results'/f'{qid}.json').read_text())
            for key in ('answer','qa','cost','runtime','raw_response'):source.pop(key,None)
            atomic(target,{**source,'config':{**source['config'],'sef_enabled':True,'sef_checkpoint':checkpoint,'sef_threshold':threshold},
                   'sef_scores':scores,'merged_passage_keys':item['pool'],'final_context_passage_keys':kept,'sef_empty_context_fallback':fallback,'model_family':a.model_family,
                   'status':'completed','control_fingerprint':fp,'snapshot_scope':'filter only; no QA answer; use run.py mode sef before scoring'})
            (output/'failed'/f'{qid}.json').unlink(missing_ok=True)
        except Exception as e:atomic(output/'failed'/f'{qid}.json',{'query_id':qid,'status':'failed','error':repr(e)})
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for i in range(0,len(items),a.workers):list(pool.map(one,items[i:i+a.workers]))
    n=sum((output/'results'/f'{x["query_id"]}.json').exists() for x in items)
    if n==a.limit:atomic(output/'closed.json',{'status':'closed','items':n})
    else:raise SystemExit('Incomplete filtering; resume missing items')


if __name__=='__main__':main()
