#!/usr/bin/env python3
"""Explicitly install one audited conditional recovery; never overwrite success."""
import argparse
import json
import time
from pathlib import Path
from budget_control_runtime import owned_output, atomic, digest
from truncation_fallback import eligible, parse_retry


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run-dir',type=Path,required=True)
    p.add_argument('--recovery-dir',type=Path,required=True)
    p.add_argument('--query-id',required=True)
    a=p.parse_args();run=owned_output(a.run_dir,[]);rec=owned_output(a.recovery_dir,[])
    identity=json.loads((run/'identity.json').read_text());contract=json.loads((run/'run-contract.json').read_text())
    item=next(x for x in identity['inputs'] if x['query_id']==a.query_id)
    target=run/'results'/f'{a.query_id}.json'
    if target.exists():raise FileExistsError('Success already exists; do not regenerate')
    failure=run/'failed'/f'{a.query_id}.json'
    if not failure.exists():raise ValueError('No failure record')
    req=json.loads((rec/'original-request.json').read_text());original=json.loads((rec/'original-response.json').read_text())
    retry=json.loads((rec/'retry-response.json').read_text());report=json.loads((rec/'recovery.json').read_text())
    if not eligible(req,original) or report['status']!='fallback_protocol_success':raise ValueError('Unverified fallback')
    if req['messages'][0]['content']!=identity['system_prompt'] or req['model']!=identity['generation']['chat_model']:
        raise ValueError('Original prompt/model mismatch')
    import pyarrow.parquet as pq
    texts={};needed=set(item['pool'])
    for shard in (Path(contract['index_root'])/'chunk_embeddings').glob('*.parquet'):
        for r in pq.read_table(shard,columns=['hash_id','content']).to_pylist():
            if r['hash_id'] in needed:texts[r['hash_id']]=r['content']
    prompt=''.join(f'Wikipedia Title: {texts[k]}\n\n' for k in item['selected'])+f'Question: {item["question"]}\nAnswer: '
    if req['messages'][1]['content']!=prompt:raise ValueError('Recovered evidence/question mismatch')
    for key in ('temperature','max_tokens','enable_thinking','chat_template_kwargs'):
        gen=identity['generation'];expected=gen.get(key,gen.get('extra_body',{}).get(key))
        if req.get(key)!=expected:raise ValueError(f'Changed {key}')
    answer=parse_retry(retry);meta={**retry.get('usage',{}),'finish_reason':retry['choices'][0]['finish_reason']}
    # Preserve raw artifacts/failed attempts and explicitly separate QA retry usage.
    row={'query_id':a.query_id,'question':item['question'],'status':'completed','fingerprint':contract['fingerprint'],
         'answer':answer,'raw_response':retry,'control_family':identity['family'],'control_mode':identity['mode'],
         'config':{'dcd_enabled':identity['family']=='dcd','sef_enabled':identity['mode']=='sef'},
         'candidate_passage_keys':item['pool'],'merged_passage_keys':item['pool'],'final_context_passage_keys':item['selected'],
         'context_count':len(item['selected']),'pre_filter_context_count':len(item['pool']),'post_filter_context_count':len(item['selected']),
         'filtered_context_count':len(item['pool'])-len(item['selected']),'context_characters':sum(len(texts[k]) for k in item['selected']),
         'estimated_context_tokens':sum(len(texts[k]) for k in item['selected'])//4,
         'qa':{'metadata':meta,'answer_protocol':'conditional_structured_retry','cache_hit':False},
         'cost':{'qa_calls':2,'dense_reranker_calls':0},'cost_scope':'failure_plus_conditional_recovery_known_attempts_only',
         'runtime':{},'conditional_fallback':{'trigger':'Answer_prefix+length+output_cap','recovery_dir':str(rec),
          'original_usage':original.get('usage'),'retry_usage':retry.get('usage'),'previous_attempt_usage':'unknown; not included',
          'latency':'N/A: original attempt wall unavailable','original_failure':json.loads(failure.read_text())}}
    atomic(target,row)
    archive=run/'failure-history';archive.mkdir(exist_ok=True)
    failure.rename(archive/f'{a.query_id}-{time.time_ns()}.json')
    rows=[json.loads(f.read_text()) for f in (run/'results').glob('*.json')]
    if len(rows)==contract['limit'] and len({r['query_id'] for r in rows})==contract['limit']:
        atomic(run/'closed.json',{'status':'closed','items':len(rows),'conditional_fallback_items':sum(bool(r.get('conditional_fallback')) for r in rows)})
    atomic(run/'conditional-recovery-ledger.json',{'recovered_query_id':a.query_id,'source':str(rec),
          'policy':'ordinary text first, exactly one structured recovery for verified output exhaustion; not global structured QA',
          'comparison_caveat':'Report original 999/1000 protocol completion separately from recovered 1000; prior failed token totals unavailable'})
    print(target)


if __name__=='__main__':main()
