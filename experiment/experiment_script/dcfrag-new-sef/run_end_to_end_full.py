#!/usr/bin/env python3
"""End-to-end resumable graph retrieval -> context -> QA runner.

Recovery is file-based: one completed JSON result per query ID. No aggregate
checkpoint is required. Gold is never read during runtime.
"""
from __future__ import annotations
import argparse,json,time,os
import requests
from qa_answer_protocol import extract_final_answer
from concurrent.futures import FIRST_COMPLETED,ThreadPoolExecutor,wait
from pathlib import Path
import yaml
from hipporag import HippoRAG
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.utils.config_utils import BaseConfig
from hipporag.prompts.prompt_template_manager import PromptTemplateManager
from hipporag.utils.misc_utils import QuerySolution
from runner_support import ROOT,DATASETS,resolve_paths,load_runtime_items,parse_sealed_index_config,index_fingerprint,write_json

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
    ap.add_argument('--workers',type=int,default=5);ap.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml')
    ap.add_argument('--module-config',type=Path,default=ROOT/'experiment/shared/common_config/dcfrag_modules.yaml')
    ap.add_argument('--candidate-snapshot-dir',type=Path,default=None,help='Read-only per-query result snapshot whose merged candidates are reused before SEF filtering.')
    ap.add_argument('--enable-dcd',action='store_true',help='Enable dual-channel candidate decoupling.')
    ap.add_argument('--enable-sef',action='store_true',help='Enable supervised evidence filtering; requires a healthy local SEF service.')
    ap.add_argument('--resume',action='store_true',help='backward-compatible alias for --execution-mode resume')
    ap.add_argument('--execution-mode',choices=('resume','all','failed'),default='resume',help='resume skips successful files; all reruns every item; failed reruns only recorded failures')
    ap.add_argument('--limit',type=int,default=1000)
    ap.add_argument('--max-query-retries',type=int,default=5,help='retries for transient model/API failures per query')
    ap.add_argument('--retry-backoff-seconds',type=float,default=5.0,help='initial exponential backoff between query retries')
    a=ap.parse_args()
    if a.workers<1 or a.limit not in (1,10,100,1000) or a.max_query_retries<0 or a.retry_backoff_seconds<0: raise SystemExit('invalid workers/limit/retry settings')
    load_dotenv_file(ROOT/'experiment/shared/common_config/.env')
    out=a.output_dir.resolve()
    owner = (ROOT / 'experiment/experiment_results/dcfrag-end-to-end-2026-02-08').resolve()
    if owner not in out.parents and out != owner:
        raise SystemExit(f'output must be inside experiment workspace: {owner}')
    results=out/'results';failed=out/'failed';results.mkdir(parents=True,exist_ok=True);failed.mkdir(parents=True,exist_ok=True)
    paths=resolve_paths(a.dataset);items=load_runtime_items(paths['queries'],a.limit)
    write_json(out/'run-contract.json', {'schema_version': 1, 'dataset': a.dataset, 'limit': a.limit, 'workers': a.workers, 'execution_mode': a.execution_mode, 'runtime_gold_access': 'none', 'runtime_input': str(paths['queries']), 'index_root': str(paths['index']), 'index_fingerprint': index_fingerprint(paths)})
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
    module_spec=yaml.safe_load(a.module_config.read_text(encoding='utf8'))['modules'];dcd_spec=module_spec['dcd'];sef_spec=module_spec['sef']
    dcd_enabled=bool(dcd_spec.get('enabled',False) or a.enable_dcd);sef_enabled=bool(sef_spec.get('enabled',False) or a.enable_sef)
    snapshot_dir=a.candidate_snapshot_dir.resolve() if a.candidate_snapshot_dir else None
    if snapshot_dir and not (snapshot_dir/'results').is_dir(): raise SystemExit(f'candidate snapshot has no results directory: {snapshot_dir}')
    contract=load_json(out/'run-contract.json');contract['modules']={'module_config':str(a.module_config),'dcd_enabled':dcd_enabled,'sef_enabled':sef_enabled,'sef_checkpoint':str(sef_spec['checkpoint']) if sef_enabled else None,'sef_input_protocol':str(sef_spec['input_format']) if sef_enabled else None,'candidate_snapshot_dir':str(snapshot_dir) if snapshot_dir else None};write_json(out/'run-contract.json',contract)
    if sef_enabled:
        status=requests.get(str(sef_spec['endpoint']).rstrip('/')+'/status',timeout=float(sef_spec['timeout_seconds'])).json()
        if not status.get('status')=='ok' or str(status.get('checkpoint'))!=str(sef_spec['checkpoint']): raise SystemExit('SEF service is unhealthy or serves an unexpected checkpoint')
    cfg=parse_sealed_index_config(paths,a.dataset,out/'index_llm_cache')
    # Keep the index-producing identity for read-only artifact lookup. The
    # runtime QA model is assigned below after the shared index is opened.
    # Native20 bypasses the dense branch below, but HippoRAG validation still requires a positive dense candidate bound.
    cfg.qa_top_k=int(dcd_spec['graph_top_k']) if dcd_enabled else 20;cfg.qa_dense_top_k=int(dcd_spec['dense_final_top_k']) if dcd_enabled else 0;cfg.qa_dense_candidate_top_k=int(dcd_spec['dense_candidate_top_k']) if dcd_enabled else 1;cfg.retrieval_top_k=30 if dcd_enabled else 20;cfg.reranker_base_url=rr['api_base'];cfg.reranker_model_name=rr['reranker_model'];cfg.llm_cache_dir=str(out/'index_llm_cache')
    qa_cfg=BaseConfig(save_dir=str(out),llm_name=gen['chat_model'],llm_base_url=gen['api_base'],llm_api_key_env='SILICONFLOW_API_KEY' if '${SILICONFLOW_API_KEY}' in str(gen.get('api_key')) else None,
        max_new_tokens=int(gen['max_tokens']),temperature=float(gen['temperature']),max_retry_attempts=0,llm_extra_body=gen['extra_body'],llm_cache_dir=str(out/'qa_llm_cache'))
    with HippoRAG(global_config=cfg) as rag:
        # The sealed index keeps its own producer identity for read-only loading.
        # Runtime retrieval/QA may intentionally use the configured QA model.
        runtime_llm = CacheOpenAI.from_experiment_config(qa_cfg)
        rag.qa_llm = runtime_llm
        rag.extraction_llm = runtime_llm
        if getattr(rag, 'rerank_filter', None) is not None:
            rag.rerank_filter.llm_infer_fn = runtime_llm.infer
        if not rag.ready_to_retrieve: rag.prepare_retrieval_objects()
        if pending and not snapshot_dir: rag.get_query_embeddings([x['question'] for x in pending])
        pm=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'});pname=a.dataset if pm.is_template_name_valid(name=f'rag_qa_{a.dataset}') else 'musique'
        def one(item, bypass_qa_cache=False, attempt=0):
            total=time.perf_counter(); native_k=20 if not dcd_enabled else int(dcd_spec['graph_top_k'])
            graph_time=0.;candidate_keys=[];candidate_ids=[];candidate_scores=[];graph=[]
            if not snapshot_dir:
                t=time.perf_counter(); solution=rag.retrieve([item['question']],num_to_retrieve=20 if not dcd_enabled else 30)[0]; graph_time=time.perf_counter()-t
                content_to_key={rag.chunk_embedding_store.get_row(k)['content']: k for k in rag.passage_node_keys};key_to_id={key:i for i,key in enumerate(rag.passage_node_keys)}
                candidate_docs=list(solution.docs[:(20 if not dcd_enabled else 30)]);candidate_keys=[content_to_key.get(doc) for doc in candidate_docs]
                if any(k is None for k in candidate_keys): raise RuntimeError('retrieved passage could not be mapped to an index key')
                graph=list(candidate_keys[:native_k]);candidate_ids=[key_to_id[k] for k in candidate_keys];candidate_scores=list(solution.doc_scores[:len(candidate_keys)])
            dense=[];dense_scores=[];dense10=[];dense_time=0.;rerank_time=0.;dense_usage={}
            merged=list(graph)
            if dcd_enabled and not snapshot_dir:
                t=time.perf_counter();dense_ids,dense_scores=rag.dense_passage_retrieval(item['question']);dense=[rag.passage_node_keys[int(x)] for x in dense_ids[:int(dcd_spec['dense_candidate_top_k'])]];dense_time=time.perf_counter()-t
                t=time.perf_counter();dense_indices=rag.passage_reranker.rerank(item['question'],[rag.chunk_embedding_store.get_row(k)['content'] for k in dense],int(dcd_spec['dense_final_top_k']));rerank_time=time.perf_counter()-t;dense10=[dense[i] for i in dense_indices]
                merged=list(dict.fromkeys(graph+dense10))[:20];dense_usage=dict(rag.passage_reranker.last_usage)
            if snapshot_dir:
                snapshot=load_json(snapshot_dir/'results'/f'{item["id"]}.json')
                if snapshot.get('status')!='completed' or snapshot.get('query_id')!=item['id'] or snapshot.get('question')!=item['question']: raise RuntimeError('candidate snapshot result is invalid')
                if snapshot['config']['dcd_enabled']!=dcd_enabled: raise RuntimeError('candidate snapshot DCD mode mismatch')
                source_contract=load_json(snapshot_dir/'run-contract.json')
                if source_contract['index_fingerprint']!=index_fingerprint(paths): raise RuntimeError('candidate snapshot index fingerprint mismatch')
                merged=list(snapshot.get('merged_passage_keys') or [])
                if not merged or len(merged)>20: raise RuntimeError('candidate snapshot must contain 1..20 merged candidates')
                candidate_keys=list(snapshot['candidate_passage_keys']);candidate_ids=list(snapshot['candidate_doc_ids']);candidate_scores=list(snapshot['candidate_doc_scores'])
                graph=list(snapshot.get('graph_top10_passage_keys') or []) if dcd_enabled else list(merged)
                dense=list(snapshot.get('dense_candidate_top30_passage_keys') or []);dense_scores=list(snapshot.get('dense_candidate_top30_scores') or [])
                dense10=list(snapshot.get('dense_rerank_top10_passage_keys') or [])
            pre_filter=list(merged);sef_scores=[];sef_fallback=False
            if sef_enabled:
                for position,key in enumerate(pre_filter):
                    text=rag.chunk_embedding_store.get_row(key)['content'];payload={'candidate_id':f'{item["id"]}:{position}:{key}','input_text':f'<question>{item["question"]}</question><context>{text}</context>','timeout_seconds':float(sef_spec['timeout_seconds'])}
                    score=requests.post(str(sef_spec['endpoint']).rstrip('/')+'/score',json=payload,timeout=float(sef_spec['timeout_seconds'])+2).json()
                    if 'probability' not in score: raise RuntimeError(f'SEF service response invalid: {score}')
                    sef_scores.append({'passage_key':key,'probability':float(score['probability']),'label':int(float(score['probability'])>=float(sef_spec['threshold']))})
                merged=[x['passage_key'] for x in sef_scores if x['label']==1]
                if not merged:
                    merged=[max(sef_scores,key=lambda x:x['probability'])['passage_key']];sef_fallback=True
            ctx=[rag.chunk_embedding_store.get_row(k)['content'] for k in merged]
            prompt=''.join(f'Wikipedia Title: {p}\n\n' for p in ctx)+f'Question: {item["question"]}\nAnswer: '
            msg=[{'role':'system','content':'Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'},{'role':'user','content':prompt}]
            t=time.perf_counter();resp,meta,hit=rag.qa_llm.infer(msg,bypass_cache=bypass_qa_cache);qa_time=time.perf_counter()-t
            try:
                ans,answer_protocol=extract_final_answer(resp,meta)
            except ValueError as exc:
                diagnostic_dir=out/'invalid_qa_responses';diagnostic_dir.mkdir(exist_ok=True)
                atomic_json(diagnostic_dir/f'{item["id"]}-attempt-{attempt}.json',{'query_id':item['id'],'response':resp,'metadata':meta,'cache_hit':bool(hit),'error':str(exc),'runtime_gold_access':'none'})
                raise ValueError(f'Invalid QA response (attempt {attempt}, cache_hit={hit}): {exc}') from exc
            if answer_protocol in ('explicit_final_answer_field_after_noncompliant_preamble','explicit_answer_with_format_violation'):
                diagnostic_dir=out/'invalid_qa_responses';diagnostic_dir.mkdir(exist_ok=True)
                atomic_json(diagnostic_dir/f'{item["id"]}-extracted-final-answer.json',{'query_id':item['id'],'response':resp,'metadata':meta,'extracted_answer':ans,'answer_protocol':answer_protocol,'format_violation':True,'reasoning_output_violation':answer_protocol=='explicit_final_answer_field_after_noncompliant_preamble','runtime_gold_access':'none'})
            return {'query_id':item['id'],'question':item['question'],'status':'completed','answer':ans,'config':{'qa_model':gen['chat_model'],'dense_reranker_model':rr['reranker_model'],'dcd_enabled':dcd_enabled,'sef_enabled':sef_enabled,'context_max_passages':20},'base_mode':'graph_ppr','candidate_doc_ids':candidate_ids,'candidate_doc_scores':candidate_scores,'candidate_passage_keys':candidate_keys,'graph_top10_passage_keys':graph if dcd_enabled else [],'dense_candidate_top30_passage_keys':dense,'dense_candidate_top30_scores':dense_scores[:len(dense)].tolist() if hasattr(dense_scores,'tolist') else list(dense_scores),'dense_rerank_top10_passage_keys':dense10,'candidate_snapshot_reused':bool(snapshot_dir),'cost_scope':'context_filter_qa_replay' if snapshot_dir else 'end_to_end','sef_empty_context_fallback':sef_fallback,'merged_passage_keys':pre_filter,'sef_filtered_passage_keys':merged,'final_context_passage_keys':merged,'pre_filter_context_count':len(pre_filter),'post_filter_context_count':len(merged),'filtered_context_count':len(pre_filter)-len(merged),'sef_scores':sef_scores,'context_count':len(ctx),'context_characters':sum(len(x) for x in ctx),'estimated_context_tokens':sum(len(x) for x in ctx)//4,'rerank':{'dense_reranker_usage':dense_usage},'qa':{'metadata':meta or {},'cache_hit':bool(hit),'answer_protocol':answer_protocol,'qa_calls':int(not hit),'qa_seconds':qa_time},'cost':{'llm_calls_total':1,'fact_rerank_calls':'included_in_retrieve','qa_calls':1,'dense_reranker_calls':int(dense_usage.get('calls',0)),'qa_cache_hits':int(bool(hit)),'llm_metadata':{'qa':meta or {},'dense_reranker':dense_usage.get('metadata',{})}},'runtime':{'total_seconds':time.perf_counter()-total,'graph_retrieval_seconds':graph_time,'dense_retrieval_seconds':dense_time,'dense_rerank_seconds':rerank_time,'qa_seconds':qa_time}}
        def execute(item):
            last_error=None; bypass_qa_cache=False
            for attempt in range(a.max_query_retries + 1):
                try:
                    row=one(item,bypass_qa_cache=bypass_qa_cache,attempt=attempt);row['runtime']['query_attempts']=attempt+1;atomic_json(results/f"{item['id']}.json",row)
                    failed_path=failed/f"{item['id']}.json"
                    if failed_path.exists(): failed_path.unlink()
                    return item['id'],True,None
                except Exception as exc:
                    last_error=exc
                    if isinstance(exc,ValueError) and str(exc).startswith('Invalid QA response'):
                        bypass_qa_cache=True
                    if attempt < a.max_query_retries:
                        delay=a.retry_backoff_seconds*(2**attempt)
                        print(f'retry query_id={item["id"]} attempt={attempt+1}/{a.max_query_retries} sleep={delay:.1f}s error={exc!r}',flush=True)
                        time.sleep(delay)
            atomic_json(failed/f"{item['id']}.json",{'query_id':item['id'],'status':'failed','error':repr(last_error),'attempts':a.max_query_retries+1})
            return item['id'],False,repr(last_error)
        # Bounded producer/consumer queue: at most ``workers`` complete
        # retrieval->rerank->context->QA tasks are in flight. Each task shares
        # this one dataset-local read-only ``rag`` instance.
        with ThreadPoolExecutor(max_workers=min(a.workers,len(pending) or 1)) as ex:
            pending_iter=iter(pending)
            futures={}
            for _ in range(min(a.workers, len(pending))):
                item=next(pending_iter, None)
                if item is None: break
                futures[ex.submit(execute,item)]=item
            count=len(done)
            while futures:
                completed,_=wait(tuple(futures), return_when=FIRST_COMPLETED)
                for f in completed:
                    futures.pop(f)
                    qid,ok,error=f.result()
                    if ok: count+=1; print(f'completed {count}/{len(items)} query_id={qid}',flush=True)
                    else: print(f'failed query_id={qid} error={error}',flush=True)
                    item=next(pending_iter, None)
                    if item is not None:
                        futures[ex.submit(execute,item)]=item
    done={item['id'] for item in items if valid_completed(results/f"{item['id']}.json")}
    if len(done)==len(items): write_json(out/'closed.json',{'status':'closed','items':len(items),'runtime_gold_access':'none','completed_dir':str(results)})
    print(f'completed={len(done)}/{len(items)}',flush=True)
if __name__=='__main__':main()
