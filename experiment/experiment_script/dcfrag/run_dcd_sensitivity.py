#!/usr/bin/env python3
"""Standalone retrieval-only DCD sensitivity collector, one shared dataset index.

Retrieve graph/dense rankings once per query; vary only candidate windows and
channel quotas on those SAME rankings. Direct rerank HTTP calls fail closed.
Gold scoring is a separate offline command; no QA is generated here.
"""
import argparse,json,hashlib,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests,yaml
from offline_analysis_common import DATASETS,ROOT,load_jsonl

VARIANTS=((10,10,10),(10,20,10),(10,30,10),(10,50,10),(5,30,15),(15,30,5))


def merge_variant(native_rank,raw_dense,indices,native_k,dense_k):
    if sorted(indices)!=list(range(len(raw_dense))):raise ValueError('Rerank must return complete unique permutation')
    native=native_rank[:native_k];dense=[raw_dense[i] for i in indices[:dense_k]]
    if len(native)!=native_k or len(dense)!=dense_k:raise ValueError('Insufficient actual channel candidates')
    return native,dense,list(dict.fromkeys(native+dense))


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,default='two_wiki');p.add_argument('--limit',type=int,choices=(1,10,100,1000),default=1);p.add_argument('--reuse-dir',type=Path,help='Read-only compatible smaller prefix; copied only after exact per-item ranking check')
    p.add_argument('--config',type=Path,default=ROOT/'experiment/shared/common_config/common_config.yaml');p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=5);p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.workers<1:raise ValueError('workers must be positive')
    print(json.dumps({'dataset':a.dataset,'n':a.limit,'workers':a.workers,'variants':VARIANTS,'planned_rerank_calls':4*a.limit,'qa_calls':0,'note':'graph fact recognition may call configured local LLM; no gold runtime'},indent=2),flush=True)
    if not a.execute:return
    # Lazy heavyweight imports: dry-run/tests do not construct a model or index.
    from hipporag import HippoRAG
    from hipporag.llm.openai_gpt import CacheOpenAI
    from hipporag.utils.config_utils import BaseConfig
    from runner_support import resolve_paths,parse_sealed_index_config,index_fingerprint,load_runtime_items
    paths=resolve_paths(a.dataset);items=load_runtime_items(paths['queries'],a.limit);cfg=yaml.safe_load(a.config.read_text());rr=cfg['model']['reranker'];gen=cfg['model']['generate_llm']
    key={'dataset':a.dataset,'ordered_ids':[x['id'] for x in items],'variants':VARIANTS,'index':index_fingerprint(paths),'config_sha256':hashlib.sha256(a.config.read_bytes()).hexdigest()}
    fingerprint=hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest();a.output.mkdir(parents=True,exist_ok=True)
    results=a.output/'results';failed=a.output/'failed';results.mkdir(exist_ok=True);failed.mkdir(exist_ok=True)
    contract={'dataset':a.dataset,'limit':a.limit,'runtime_input':str(paths['queries']),'index_root':str(paths['index']),'index_fingerprint':key['index'],'fingerprint':fingerprint,'workers':a.workers,'scope':'retrieval and rerank only','runtime_gold_access':'none'}
    def atomic(path,obj):
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2));tmp.replace(path)
    contractpath=a.output/'run-contract.json'
    if contractpath.exists() and json.loads(contractpath.read_text())['fingerprint']!=fingerprint:raise ValueError('Incompatible existing output')
    contractpath.write_text(json.dumps(contract,indent=2))
    if a.reuse_dir:
        oldc=json.loads((a.reuse_dir/'run-contract.json').read_text())
        if oldc['dataset']!=a.dataset or oldc['index_fingerprint']!=key['index'] or oldc['limit']>=a.limit:raise ValueError('Invalid reuse source')
        oldids=[x['id'] for x in load_runtime_items(paths['queries'],oldc['limit'])]
        if oldids!=key['ordered_ids'][:oldc['limit']]:raise ValueError('Reuse ordered-prefix mismatch')
        for qid in oldids:
            old=json.loads((a.reuse_dir/'results'/f'{qid}.json').read_text())
            if old.get('status')!='completed':raise ValueError('Invalid reuse item')
            # Ranking is frozen source data; require it before avoiding retrieval.
            old['fingerprint']=fingerprint;old['reused_from']=str(a.reuse_dir.resolve())
            atomic(results/f'{qid}.json',old)
    native_cfg=parse_sealed_index_config(paths,a.dataset,a.output/'index_llm_cache');native_cfg.retrieval_top_k=30
    qa_cfg=BaseConfig(save_dir=str(a.output),llm_name=gen['chat_model'],llm_base_url=gen['api_base'],max_new_tokens=int(gen['max_tokens']),temperature=float(gen['temperature']),llm_extra_body=gen['extra_body'],llm_cache_dir=str(a.output/'runtime_llm_cache'))
    with HippoRAG(global_config=native_cfg) as rag:
        llm=CacheOpenAI.from_experiment_config(qa_cfg);rag.qa_llm=llm;rag.extraction_llm=llm
        if getattr(rag,'rerank_filter',None):rag.rerank_filter.llm_infer_fn=llm.infer
        if not rag.ready_to_retrieve:rag.prepare_retrieval_objects()
        content_to_key={rag.chunk_embedding_store.get_row(k)['content']:k for k in rag.passage_node_keys}
        pending=[]
        for item in items:
            pth=results/f'{item["id"]}.json'
            if pth.exists():
                row=json.loads(pth.read_text())
                if row.get('status')=='completed' and row.get('fingerprint')==fingerprint:continue
            pending.append(item)
        if pending:rag.get_query_embeddings([x['question'] for x in pending])
        def one(item):
            qid=item['id']
            try:
                begin=time.perf_counter();sol=rag.retrieve([item['question']],num_to_retrieve=30)[0];native=[content_to_key[t] for t in sol.docs[:30]]
                dense_ids,dense_scores=rag.dense_passage_retrieval(item['question']);raw=[rag.passage_node_keys[int(i)] for i in dense_ids[:50]]
                if len(native)<20 or len(raw)<50:raise ValueError('Actual retrieval does not supply Native20/Dense50')
                ranked={};calls=[]
                for window in (10,20,30,50):
                    texts=[rag.chunk_embedding_store.get_row(k)['content'] for k in raw[:window]];tick=time.perf_counter()
                    resp=requests.post(rr['api_base'].rstrip('/')+'/rerank',json={'model':rr['reranker_model'],'query':item['question'],'documents':texts,'top_n':window},timeout=120);resp.raise_for_status()
                    indices=[x['index'] for x in resp.json()['results']]
                    if sorted(indices)!=list(range(window)):raise ValueError('Reranker returned incomplete/duplicate indices')
                    ranked[window]=indices;calls.append({'window':window,'seconds':time.perf_counter()-tick})
                variants={}
                for nk,window,dk in VARIANTS:
                    ns,ds,merged=merge_variant(native,raw[:window],ranked[window],nk,dk)
                    variants[f'native{nk}-raw{window}-dense{dk}']={'native_keys':ns,'dense_keys':ds,'merged_keys':merged,'unique_count':len(merged)}
                atomic(results/f'{qid}.json',{'query_id':qid,'question':item['question'],'status':'completed','fingerprint':fingerprint,'native_rank':native,'dense_raw50':raw,'variants':variants,'rerank_calls':calls,'total_seconds':time.perf_counter()-begin})
                (failed/f'{qid}.json').unlink(missing_ok=True)
            except Exception as e:atomic(failed/f'{qid}.json',{'query_id':qid,'status':'failed','error':repr(e)})
        with ThreadPoolExecutor(max_workers=a.workers) as pool:list(pool.map(one,pending))
    complete=0
    for item in items:
        path=results/f'{item["id"]}.json'
        if path.exists():
            row=json.loads(path.read_text())
            complete+=row.get('status')=='completed' and row.get('fingerprint')==fingerprint
    atomic(a.output/'reconciliation.json',{'requested':len(items),'completed':complete,'failed':len(list(failed.glob('*.json'))),'qa_generated':False})
    if complete==len(items):atomic(a.output/'closed.json',{'items':complete,'status':'closed'})
if __name__=='__main__':main()
