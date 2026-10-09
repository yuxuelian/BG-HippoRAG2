#!/usr/bin/env python3
"""End-to-end resumable graph retrieval -> context -> QA runner.

Recovery is file-based: one completed JSON result per query ID. No aggregate
checkpoint is required. Gold is never read during runtime.
"""
from __future__ import annotations
import argparse,json,time,os
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import yaml
from hipporag import HippoRAG
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.utils.config_utils import BaseConfig
from hipporag.prompts.prompt_template_manager import PromptTemplateManager
from hipporag.utils.misc_utils import QuerySolution
from runner_support import ROOT,DATASETS,resolve_paths,load_runtime_items,parse_sealed_index_config,write_json

def load_dotenv_file(path):
    """Load project runtime secrets without printing or persisting their values."""
    if not path.exists():
        return
    for raw in path.read_text(encoding='utf8').splitlines():
        line=raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key,value=line.split('=',1)
        key=key.strip(); value=value.strip().strip('\\"').strip("'")
        if key:
            os.environ.setdefault(key,value)

def load_json(path): return json.loads(path.read_text(encoding='utf8'))
def json_default(value):
    if hasattr(value, 'item'):
        return value.item()
    if hasattr(value, 'tolist'):
        return value.tolist()
    raise TypeError(f'Object of type {type(value).__name__} is not JSON serializable')
def atomic_json(path,payload):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2,sort_keys=True,default=json_default)+'\n',encoding='utf8')
    tmp.replace(path)
def valid_completed(path):
    try: return path.is_file() and load_json(path).get('status')=='completed'
    except (OSError,json.JSONDecodeError): return False

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--dataset',choices=DATASETS,required=True);ap.add_argument('--output-dir',type=Path,required=True)
    ap.add_argument('--workers',type=int,default=2);ap.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml')
    ap.add_argument('--resume',action='store_true',help='backward-compatible alias for --execution-mode resume')
    ap.add_argument('--execution-mode',choices=('resume','all','failed'),default='resume',help='resume skips successful files; all reruns every item; failed reruns only recorded failures')
    ap.add_argument('--limit',type=int,default=1000)
    ap.add_argument('--max-query-retries',type=int,default=5,help='retries for transient model/API failures per query')
    ap.add_argument('--retry-backoff-seconds',type=float,default=5.0,help='initial exponential backoff between query retries')
    a=ap.parse_args()
    if a.workers<1 or a.limit not in (100,1000) or a.max_query_retries<0 or a.retry_backoff_seconds<0: raise SystemExit('invalid workers/limit/retry settings')
    load_dotenv_file(ROOT/'experiment/shared/common_config/.env')
    out=a.output_dir.resolve();results=out/'results';failed=out/'failed';results.mkdir(parents=True,exist_ok=True);failed.mkdir(parents=True,exist_ok=True)
    paths=resolve_paths(a.dataset);items=load_runtime_items(paths['queries'],a.limit)
    done={item['id'] for item in items if valid_completed(results/f"{item['id']}.json")}
    failed_ids={item['id'] for item in items if (failed/f"{item['id']}.json").is_file()}
    if a.execution_mode == 'resume':
        pending=[item for item in items if item['id'] not in done]
    elif a.execution_mode == 'all':
        pending=list(items)
    else:
        pending=[item for item in items if item['id'] in failed_ids]
    print(f'loaded mode={a.execution_mode} completed={len(done)} failed_records={len(failed_ids)} pending={len(pending)} total={len(items)} workers={a.workers}',flush=True)
    spec=yaml.safe_load(a.config.read_text(encoding='utf8'));gen=spec['model']['generate_llm'];rr=spec['model']['reranker']
    cfg=parse_sealed_index_config(paths,a.dataset,out/'index_llm_cache')
    # Keep the index-producing identity for read-only artifact lookup. The
    # runtime QA model is assigned below after the shared index is opened.
    cfg.qa_top_k=10;cfg.qa_dense_top_k=10;cfg.qa_dense_candidate_top_k=30;cfg.retrieval_top_k=30;cfg.reranker_base_url=rr['api_base'];cfg.reranker_model_name=rr['reranker_model'];cfg.llm_cache_dir=str(out/'index_llm_cache')
    qa_cfg=BaseConfig(save_dir=str(out),llm_name=gen['chat_model'],llm_base_url=gen['api_base'],llm_api_key_env='SILICONFLOW_API_KEY' if '${SILICONFLOW_API_KEY}' in str(gen.get('api_key')) else None,max_new_tokens=int(gen.get('max_tokens',2000)),temperature=float(gen.get('temperature',0)),max_retry_attempts=0,llm_extra_body=gen.get('extra_body'),llm_cache_dir=str(out/'qa_llm_cache'))
    with HippoRAG(global_config=cfg) as rag:
        rag.qa_llm=CacheOpenAI.from_experiment_config(qa_cfg)
        if not rag.ready_to_retrieve: rag.prepare_retrieval_objects()
        if pending: rag.get_query_embeddings([x['question'] for x in pending])
        pm=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'});pname=a.dataset if pm.is_template_name_valid(name=f'rag_qa_{a.dataset}') else 'musique'
        def one(item):
            total=time.perf_counter()
            t=time.perf_counter(); solution=rag.retrieve([item['question']],num_to_retrieve=30)[0]; graph_time=time.perf_counter()-t
            # Preserve only the fixed candidate pool and graph Top-10.
            content_to_key={rag.chunk_embedding_store.get_row(k)['content']: k for k in rag.passage_node_keys}
            key_to_id={key: i for i, key in enumerate(rag.passage_node_keys)}
            candidate_docs=list(solution.docs[:30]); candidate_keys=[content_to_key.get(doc) for doc in candidate_docs]
            if any(k is None for k in candidate_keys): raise RuntimeError('retrieved passage could not be mapped to an index key')
            graph=list(candidate_keys[:10]); candidate_ids=[key_to_id[k] for k in candidate_keys]; candidate_scores=list(solution.doc_scores[:30])
            t=time.perf_counter();dense_ids,dense_scores=rag.dense_passage_retrieval(item['question']);dense=[rag.passage_node_keys[int(x)] for x in dense_ids[:30]];dense_time=time.perf_counter()-t
            t=time.perf_counter();dense_indices=rag.passage_reranker.rerank(item['question'],[rag.chunk_embedding_store.get_row(k)['content'] for k in dense],10);rerank_time=time.perf_counter()-t;dense10=[dense[i] for i in dense_indices]
            merged=list(dict.fromkeys(graph+dense10))[:20];ctx=[rag.chunk_embedding_store.get_row(k)['content'] for k in merged]
            prompt=''.join(f'Wikipedia Title: {p}\n\n' for p in ctx)+f'Question: {item["question"]}\nThought: ';msg=pm.render(name=f'rag_qa_{pname}',prompt_user=prompt);t=time.perf_counter();resp,meta,hit=rag.qa_llm.infer(msg);qa_time=time.perf_counter()-t;ans=resp.split('Answer:',1)[1].strip() if 'Answer:' in resp else resp
            dense_usage=dict(rag.passage_reranker.last_usage)
            return {'query_id':item['id'],'question':item['question'],'status':'completed','answer':ans,'config':{'qa_model':gen['chat_model'],'dense_reranker_model':rr['reranker_model'],'candidate_top_l':30,'graph_top_k':10,'dense_rerank_top_k':10,'context_max_passages':20},'base_mode':'graph_ppr','candidate_doc_ids':candidate_ids,'candidate_doc_scores':candidate_scores,'candidate_passage_keys':candidate_keys,'graph_top10_passage_keys':graph,'dense_candidate_top30_passage_keys':dense,'dense_candidate_top30_scores':dense_scores[:30].tolist(),'dense_rerank_top10_passage_keys':dense10,'merged_passage_keys':merged,'context_count':len(ctx),'context_characters':sum(len(x) for x in ctx),'estimated_context_tokens':sum(len(x) for x in ctx)//4,'rerank':{'dense_reranker_usage':dense_usage},'qa':{'metadata':meta or {},'cache_hit':bool(hit),'qa_calls':1,'qa_seconds':qa_time},'cost':{'llm_calls_total':1,'fact_rerank_calls':'included_in_retrieve','qa_calls':1,'dense_reranker_calls':int(dense_usage.get('calls',0)),'qa_cache_hits':int(bool(hit)),'llm_metadata':{'qa':meta or {},'dense_reranker':dense_usage.get('metadata',{})}},'runtime':{'total_seconds':time.perf_counter()-total,'graph_retrieval_seconds':graph_time,'dense_retrieval_seconds':dense_time,'dense_rerank_seconds':rerank_time,'qa_seconds':qa_time}}
        def execute(item):
            last_error=None
            for attempt in range(a.max_query_retries + 1):
                try:
                    row=one(item);row['runtime']['query_attempts']=attempt+1;atomic_json(results/f"{item['id']}.json",row)
                    failed_path=failed/f"{item['id']}.json"
                    if failed_path.exists(): failed_path.unlink()
                    return item['id'],True,None
                except Exception as exc:
                    last_error=exc
                    if attempt < a.max_query_retries:
                        delay=a.retry_backoff_seconds*(2**attempt)
                        print(f'retry query_id={item["id"]} attempt={attempt+1}/{a.max_query_retries} sleep={delay:.1f}s error={exc!r}',flush=True)
                        time.sleep(delay)
            atomic_json(failed/f"{item['id']}.json",{'query_id':item['id'],'status':'failed','error':repr(last_error),'attempts':a.max_query_retries+1})
            return item['id'],False,repr(last_error)
        with ThreadPoolExecutor(max_workers=min(a.workers,len(pending) or 1)) as ex:
            fs={ex.submit(execute,item):item for item in pending};count=len(done)
            for f in as_completed(fs):
                qid,ok,error=f.result()
                if ok:count+=1;print(f'completed {count}/{len(items)} query_id={qid}',flush=True)
                else:print(f'failed query_id={qid} error={error}',flush=True)
    done={item['id'] for item in items if valid_completed(results/f"{item['id']}.json")}
    if len(done)==len(items): write_json(out/'closed.json',{'status':'closed','items':len(items),'runtime_gold_access':'none','completed_dir':str(results)})
    print(f'completed={len(done)}/{len(items)}',flush=True)
if __name__=='__main__':main()
