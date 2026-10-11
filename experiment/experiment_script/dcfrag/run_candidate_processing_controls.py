#!/usr/bin/env python3
"""Snapshot-only DCD sorting controls. Default is dry planning; --execute invokes local services.

Never retrieves or loads indexes/models; gold-free contexts are read from corpus.
Output uses the established per-query schema for the offline scorer.
"""
import argparse,hashlib,json,os,time
from pathlib import Path
import requests,yaml
from concurrent.futures import ThreadPoolExecutor
from offline_analysis_common import DATASETS,read_results,load_jsonl,ROOT
from qa_answer_protocol import extract_final_answer


def rrf_order(merged,native,dense,constant=60):
    nr={k:i+1 for i,k in enumerate(native)};dr={k:i+1 for i,k in enumerate(dense)}
    scores={k:(1/(constant+nr[k]) if k in nr else 0)+(1/(constant+dr[k]) if k in dr else 0) for k in merged}
    return sorted(merged,key=lambda k:-scores[k]) # stable source order breaks ties


def atomic_json(path,payload):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2));temp.replace(path)


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--snapshot-dir',type=Path,required=True)
    p.add_argument('--mode',choices=('all','rrf-order','bge-rerank-order'),required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml');p.add_argument('--workers',type=int,default=5)
    p.add_argument('--rrf-constant',type=int,default=60);p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1 or a.rrf_constant<1:raise ValueError('Invalid workers/RRF constant')
    rows,contract=read_results(a.snapshot_dir)
    if contract['dataset']!=a.dataset or any(not r['config']['dcd_enabled'] for r in rows):raise ValueError('Expected same-dataset DCD snapshot')
    # Restrict source artifacts to known successful snapshot IDs and validated read-only corpus.
    corpus={}
    for r in load_jsonl(ROOT/'experiment/shared/01_corpora'/a.dataset/'corpus.jsonl'):
        text=r['content'];corpus['chunk-'+hashlib.md5(text.encode()).hexdigest()]=text
    missing={k for r in rows for k in r['merged_passage_keys'] if k not in corpus}
    if missing:
        # Runtime index can contain passage text variants absent from corpus.jsonl.
        # Read ONLY text metadata, never the embedding/index into a second instance.
        import pyarrow.parquet as pq
        index_root=Path(contract['index_root'])
        for shard in sorted((index_root/'chunk_embeddings').glob('*.parquet')):
            for row in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
                if row['hash_id'] in missing:corpus[row['hash_id']]=row['content']
    cfg=yaml.safe_load(a.config.read_text());gen=cfg['model']['generate_llm'];rerank=cfg['model']['reranker']
    for r in rows:
        if any(k not in corpus for k in r['merged_passage_keys']):raise ValueError('Snapshot key not in corpus')
    plan={'dataset':a.dataset,'mode':a.mode,'n':len(rows),'planned_qa_calls':len(rows),'planned_rerank_calls':len(rows) if a.mode=='bge-rerank-order' else 0,
          'snapshot':str(a.snapshot_dir.resolve()),'cost_scope':'sorting_qa_replay','no_gold_runtime':True,'rrf_constant':a.rrf_constant}
    print(json.dumps(plan,indent=2),flush=True)
    if not a.execute:return
    a.output.mkdir(parents=True,exist_ok=True);results=a.output/'results';results.mkdir(exist_ok=True);failed=a.output/'failed';failed.mkdir(exist_ok=True)
    fingerprint=hashlib.sha256(json.dumps({'plan':plan,'config_sha':hashlib.sha256(a.config.read_bytes()).hexdigest()},sort_keys=True).encode()).hexdigest()
    contract.update({'candidate_snapshot':str(a.snapshot_dir.resolve()),'control_mode':a.mode,'control_fingerprint':fingerprint,'workers':a.workers})
    atomic_json(a.output/'run-contract.json',contract)
    def one(source):
        qid=source['query_id'];path=results/f'{qid}.json'
        if path.exists():
            old=json.loads(path.read_text())
            if old.get('status')=='completed' and old.get('control_fingerprint')==fingerprint:return
            raise ValueError('Existing incompatible control result; choose new output')
        try:
            start=time.perf_counter();merged=source['merged_passage_keys'];keys=list(merged)
            if a.mode=='rrf-order':keys=rrf_order(keys,source['graph_top10_passage_keys'],source['dense_rerank_top10_passage_keys'],a.rrf_constant)
            if a.mode=='bge-rerank-order':
                resp=requests.post(rerank['api_base'].rstrip('/')+'/rerank',json={'model':rerank['reranker_model'],'query':source['question'],'documents':[corpus[k] for k in keys],'top_n':len(keys)},timeout=120);resp.raise_for_status()
                indices=[r['index'] for r in resp.json()['results']]
                if sorted(indices)!=list(range(len(keys))):raise ValueError('Reranker returned incomplete/duplicate permutation')
                keys=[keys[i] for i in indices]
            if set(keys)!=set(merged) or len(keys)!=len(merged):raise ValueError('Order-only control changed evidence set')
            texts=[corpus[k] for k in keys];prompt=''.join(f'Wikipedia Title: {t}\n\n' for t in texts)+f'Question: {source["question"]}\nAnswer: '
            payload={'model':gen['chat_model'],'messages':[{'role':'system','content':'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'},{'role':'user','content':prompt}],
                     'temperature':gen['temperature'],'max_tokens':gen['max_tokens'],**gen['extra_body']}
            tick=time.perf_counter();response=requests.post(gen['api_base'].rstrip('/')+'/chat/completions',json=payload,timeout=600);response.raise_for_status();body=response.json();choice=body['choices'][0];meta={**body.get('usage',{}),'finish_reason':choice['finish_reason']}
            answer,protocol=extract_final_answer(choice['message']['content'],meta)
            row={k:source[k] for k in ('query_id','question','candidate_doc_ids','candidate_doc_scores','candidate_passage_keys','graph_top10_passage_keys','dense_candidate_top30_passage_keys','dense_rerank_top10_passage_keys','merged_passage_keys')}
            row.update({'status':'completed','answer':answer,'control_fingerprint':fingerprint,'control_mode':a.mode,'config':{**source['config'],'sef_enabled':False},'final_context_passage_keys':keys,
                        'pre_filter_context_count':len(keys),'post_filter_context_count':len(keys),'filtered_context_count':0,'context_count':len(keys),'context_characters':sum(map(len,texts)),
                        'estimated_context_tokens':sum(map(len,texts))//4,'qa':{'metadata':meta,'answer_protocol':protocol,'cache_hit':False},
                        'cost':{'qa_calls':1,'dense_reranker_calls':int(a.mode=='bge-rerank-order')},'cost_scope':'sorting_qa_replay',
                        'runtime':{'total_seconds':time.perf_counter()-start,'qa_seconds':time.perf_counter()-tick}})
            atomic_json(path,row);(failed/f'{qid}.json').unlink(missing_ok=True)
        except Exception as e:atomic_json(failed/f'{qid}.json',{'query_id':qid,'status':'failed','error':repr(e)})
    with ThreadPoolExecutor(max_workers=a.workers) as pool:list(pool.map(one,rows))
    done=sum((results/f'{r["query_id"]}.json').exists() for r in rows)
    if done==len(rows):atomic_json(a.output/'closed.json',{'status':'closed','items':done})
    print(json.dumps({'completed':done,'requested':len(rows),'failed':len(list(failed.glob('*.json')))}))
if __name__=='__main__':main()
