#!/usr/bin/env python3
"""Independent snapshot replay of SEF empty-context fallback vs no fallback.

Uses EXISTING SEF scores: no BERT calls, no retrieval. No fallback means truly
empty context prompt (question-only), not an arbitrary recovered passage.
"""
import argparse,hashlib,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests,yaml
from offline_analysis_common import read_results,ROOT,load_jsonl
from qa_answer_protocol import extract_final_answer


def choose_keys(row,fallback):
    scores=row['sef_scores'];keys=[s['passage_key'] for s in scores if s['label']==1]
    if not keys and fallback and scores:keys=[max(scores,key=lambda s:s['probability'])['passage_key']]
    return keys


def main():
    p=argparse.ArgumentParser();p.add_argument('--sef-snapshot-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--fallback',choices=('enabled','disabled'),required=True);p.add_argument('--workers',type=int,default=5)
    p.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml');p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1:raise ValueError('Invalid workers')
    rows,contract=read_results(a.sef_snapshot_dir);fallback=a.fallback=='enabled'
    if any(not r['config'].get('sef_enabled') or len(r.get('sef_scores',[]))!=len(r['merged_passage_keys']) for r in rows):raise ValueError('Expected complete SEF-scored snapshots')
    empty=sum(not choose_keys(r,False) for r in rows)
    print(json.dumps({'n':len(rows),'empty_before_fallback':empty,'fallback':fallback,'planned_qa_calls':len(rows),'sef_calls':0,'context_for_empty_disabled':'question only; no evidence'},indent=2))
    if not a.execute:return
    if a.output.exists():raise FileExistsError('Use new output control directory')
    import pyarrow.parquet as pq
    context={}
    for shard in sorted((Path(contract['index_root'])/'chunk_embeddings').glob('*.parquet')):
        for r in pq.read_table(shard,columns=['hash_id','content']).to_pylist():context[r['hash_id']]=r['content']
    cfg=yaml.safe_load(a.config.read_text());gen=cfg['model']['generate_llm'];a.output.mkdir(parents=True)
    results=a.output/'results';results.mkdir();failed=a.output/'failed';failed.mkdir();contract.update({'fallback_control':a.fallback,'cost_scope':'filter_decision_QA_replay','workers':a.workers})
    (a.output/'run-contract.json').write_text(json.dumps(contract,indent=2))
    def atomic(path,row):
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(row,ensure_ascii=False,indent=2));tmp.replace(path)
    def one(source):
        qid=source['query_id']
        try:
            tick=time.perf_counter();keys=choose_keys(source,fallback);texts=[context[k] for k in keys]
            prompt=''.join(f'Wikipedia Title: {text}\n\n' for text in texts)+f'Question: {source["question"]}\nAnswer: '
            r=requests.post(gen['api_base'].rstrip('/')+'/chat/completions',json={'model':gen['chat_model'],'messages':[{'role':'system','content':'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'},{'role':'user','content':prompt}],'max_tokens':gen['max_tokens'],'temperature':gen['temperature'],**gen['extra_body']},timeout=600);r.raise_for_status();body=r.json();choice=body['choices'][0];meta={**body.get('usage',{}),'finish_reason':choice['finish_reason']}
            answer,protocol=extract_final_answer(choice['message']['content'],meta)
            row={k:source[k] for k in ('query_id','question','config','candidate_passage_keys','merged_passage_keys','sef_scores')}
            row.update({'status':'completed','answer':answer,'final_context_passage_keys':keys,'context_count':len(keys),'pre_filter_context_count':len(source['merged_passage_keys']),'post_filter_context_count':len(keys),'filtered_context_count':len(source['merged_passage_keys'])-len(keys),
                        'context_characters':sum(map(len,texts)),'estimated_context_tokens':sum(map(len,texts))//4,'fallback_control':a.fallback,'qa':{'metadata':meta,'answer_protocol':protocol},'cost':{'qa_calls':1,'dense_reranker_calls':0},'runtime':{'total_seconds':time.perf_counter()-tick,'qa_seconds':time.perf_counter()-tick},'cost_scope':'filter_decision_QA_replay'})
            atomic(results/f'{qid}.json',row)
        except Exception as e:atomic(failed/f'{qid}.json',{'query_id':qid,'status':'failed','error':repr(e)})
    with ThreadPoolExecutor(max_workers=a.workers) as ex:list(ex.map(one,rows))
    completed=len(list(results.glob('*.json')))
    if completed==len(rows):atomic(a.output/'closed.json',{'status':'closed','items':completed})
    atomic(a.output/'control-summary.json',{'requested':len(rows),'completed':completed,'failed':len(rows)-completed,'empty_before_fallback':empty})
if __name__=='__main__':main()
