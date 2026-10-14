#!/usr/bin/env python3
"""Gold-blind QA replay for one frozen DCD sensitivity variant.

Default planning only. Does not retrieve or load model weights/index vectors.
Writes the established runtime result schema for the offline QA/evidence scorer.
"""
import argparse,hashlib,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests,yaml
from offline_analysis_common import DATASETS,ROOT,read_results,load_jsonl
from qa_answer_protocol import extract_final_answer
from conditional_qa_recovery import request_with_conditional_recovery


def atomic(path,payload):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2));temp.replace(path)


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--snapshot-dir',type=Path,required=True)
    p.add_argument('--variant',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=5)
    p.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml');p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1:raise ValueError('workers must be positive')
    rows,source_contract=read_results(a.snapshot_dir)
    if source_contract['dataset']!=a.dataset:raise ValueError('Snapshot dataset mismatch')
    for row in rows:
        if a.variant not in row['variants']:raise ValueError('Unknown/missing variant')
    cfg=yaml.safe_load(a.config.read_text());gen=cfg['model']['generate_llm']
    corpus={}
    for row in load_jsonl(ROOT/'experiment/shared/01_corpora'/a.dataset/'corpus.jsonl'):
        corpus['chunk-'+hashlib.md5(row['content'].encode()).hexdigest()]=row['content']
    missing={k for row in rows for k in row['variants'][a.variant]['merged_keys'] if k not in corpus}
    if missing:
        import pyarrow.parquet as pq
        for shard in sorted((Path(source_contract['index_root'])/'chunk_embeddings').glob('*.parquet')):
            for row in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
                if row['hash_id'] in missing:corpus[row['hash_id']]=row['content']
    if any(k not in corpus for row in rows for k in row['variants'][a.variant]['merged_keys']):raise ValueError('Missing exact indexed context')
    # Hash candidate sequence + question and source contract, not just paths.
    key={'config_sha256':hashlib.sha256(a.config.read_bytes()).hexdigest(),'variant':a.variant,'source_contract':source_contract,
         'inputs':[(row['query_id'],row['question'],row['variants'][a.variant]['merged_keys']) for row in rows]}
    fingerprint=hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()
    print(json.dumps({'dataset':a.dataset,'variant':a.variant,'n':len(rows),'planned_new_qa_calls_max':len(rows),'cost_scope':'candidate_qa_replay','runtime_gold_access':'none'},indent=2),flush=True)
    if not a.execute:return
    a.output.mkdir(parents=True,exist_ok=True);results=a.output/'results';failed=a.output/'failed';results.mkdir(exist_ok=True);failed.mkdir(exist_ok=True)
    contract={**source_contract,'variant':a.variant,'fingerprint':fingerprint,'workers':a.workers,'cost_scope':'candidate_qa_replay','runtime_gold_access':'none'}
    cp=a.output/'run-contract.json'
    if cp.exists() and json.loads(cp.read_text()).get('fingerprint')!=fingerprint:raise ValueError('Incompatible output contract')
    atomic(cp,contract)
    pending=[]
    for row in rows:
        path=results/f'{row["query_id"]}.json'
        if path.exists():
            old=json.loads(path.read_text())
            if old.get('status')=='completed' and old.get('fingerprint')==fingerprint:continue
            raise ValueError('Invalid/incompatible result; use isolated recovery directory')
        pending.append(row)
    print(f'reused={len(rows)-len(pending)} pending={len(pending)}',flush=True)
    def one(source):
        qid=source['query_id']
        try:
            start=time.perf_counter();v=source['variants'][a.variant];keys=v['merged_keys'];texts=[corpus[k] for k in keys]
            prompt=''.join(f'Wikipedia Title: {text}\n\n' for text in texts)+f'Question: {source["question"]}\nAnswer: '
            payload={'model':gen['chat_model'],'temperature':gen['temperature'],'max_tokens':gen['max_tokens'],**gen['extra_body'],
                     'messages':[{'role':'system','content':'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'},{'role':'user','content':prompt}]}
            body,recovery=request_with_conditional_recovery(gen['api_base'],payload);choice=body['choices'][0];meta={**body.get('usage',{}),'finish_reason':choice['finish_reason']}
            answer,protocol=extract_final_answer(choice['message']['content'],meta)
            row={'query_id':qid,'question':source['question'],'status':'completed','answer':answer,'fingerprint':fingerprint,'variant':a.variant,
                 'candidate_passage_keys':source['native_rank'],'candidate_doc_ids':[],'candidate_doc_scores':[],
                 'graph_top10_passage_keys':v['native_keys'],'dense_rerank_top10_passage_keys':v['dense_keys'],'dense_candidate_top30_passage_keys':source['dense_raw50'],
                 'merged_passage_keys':keys,'final_context_passage_keys':keys,'context_count':len(keys),'pre_filter_context_count':len(keys),'post_filter_context_count':len(keys),'filtered_context_count':0,
                 'context_characters':sum(map(len,texts)),'estimated_context_tokens':sum(map(len,texts))//4,
                 'qa':{'metadata':meta,'answer_protocol':protocol if not recovery['used'] else 'conditional_structured_retry','cache_hit':False},'conditional_fallback':recovery,'cost':{'qa_calls':1+int(recovery['used']),'dense_reranker_calls':0},
                 'cost_scope':'candidate_qa_replay','runtime':{'total_seconds':time.perf_counter()-start,'qa_seconds':time.perf_counter()-start}}
            atomic(results/f'{qid}.json',row);(failed/f'{qid}.json').unlink(missing_ok=True)
        except Exception as e:atomic(failed/f'{qid}.json',{'query_id':qid,'status':'failed','error':repr(e)})
    with ThreadPoolExecutor(max_workers=a.workers) as pool:list(pool.map(one,pending))
    count=sum((results/f'{r["query_id"]}.json').exists() for r in rows)
    if count==len(rows):atomic(a.output/'closed.json',{'status':'closed','items':count})
    print(json.dumps({'completed':count,'requested':len(rows),'failed':len(list(failed.glob('*.json')))}))
if __name__=='__main__':main()
