#!/usr/bin/env python3
"""D03 slot-bound path validation and local swap, frozen same-set replay."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib,json,subprocess,threading,time
from pathlib import Path
import requests
import pyarrow.parquet as pq
from slot_order import validate_slots,validate_binding,make_units,verifier_accepts,local_order,CHECKS
from qa_answer_protocol import extract_final_answer
from sensitivity_format_recovery import recovery_payload,parse_recovery

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parent.parent
QA='http://127.0.0.1:9999/v1';RR='http://127.0.0.1:12002/v1';MODEL='Qwen3.5-9B-AWQ-4bit';RRMODEL='bge-reranker-v2-m3'
GEN={'model':MODEL,'temperature':0,'max_tokens':2000,'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}}
SYSTEM='Answer the question using the supplied context. Return only Answer: followed by a concise answer. Do not provide reasoning, analysis, explanations, or a thinking trace.'

def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def atomic(p,x):
    p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def payload(q,keys,texts):return {**GEN,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':''.join(f'Wikipedia Title: {texts[k]}\n\n' for k in keys)+f'Question: {q}\nAnswer: '}]}
def post(path,url,obj):
    ph=digest(obj)
    if path.exists():
        r=load(path)
        if r['payload_sha256']!=ph or r['status']!='responded':raise ValueError(f'Uncertain or incompatible previous request {path}')
    else:
        atomic(path,{'status':'started','at':now(),'url':url,'payload_sha256':ph,'payload':obj})
        start=time.monotonic();response=requests.post(url,json=obj,timeout=240,allow_redirects=False)
        r={'status':'responded','at':now(),'url':url,'payload_sha256':ph,'payload':obj,'http_status':response.status_code,'raw':response.text,'seconds':time.monotonic()-start};atomic(path,r)
    if r['http_status']!=200:raise ValueError(f'HTTP failure {path}')
    return json.loads(r['raw'])

def structured(system,data,name,schema,budget):
    return {**GEN,'max_tokens':budget,'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],
            'response_format':{'type':'json_schema','json_schema':{'name':name,'strict':True,'schema':schema}}}
def objschema(props):return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
def proposal_payload(q):
    slot=objschema({'id':{'type':'string'},'query':{'type':'string'},'depends_on':{'type':'array','items':{'type':'string'},'maxItems':3},'value_type':{'type':'string'}})
    schema=objschema({'abstain':{'type':'boolean'},'answer_slot':{'type':'string'},'slots':{'type':'array','items':slot,'maxItems':4}})
    instruction=('You are a query compiler, NOT an answerer or evidence sufficiency judge. No evidence is provided at this stage. Lack of known answers is NEVER a reason to abstain. Convert the question into 1-4 sequential lookup slots. Return JSON only. '
        'Each query states one unresolved entity or attribute lookup, with constraints from the question. Refer to prior slots as {id}; depends_on lists all such prior IDs. '
        'answer_slot identifies the requested output and need not be the last slot; later slots can verify filters. Do not replace the answer with a filter value such as a date or country. '
        'Describe lookups rather than forcing factual subject/object direction. For example: Who wrote the song by the band whose singer is Arin? s1=find band with singer Arin, s2=find song by {s1}, s3=find writer of {s2}; answer_slot=s3. '
        'Use abstain=true ONLY for an explicit comparison requiring two independent branches (earlier/later/both/which of two), or an unintelligible question. Ordinary multi-hop lookup must use abstain=false and concrete nonempty slots. '
        'Example input: Where was the mentor of fictional athlete Luma born? Example JSON: {"abstain":false,"answer_slot":"s2","slots":[{"id":"s1","query":"Who was the mentor of Luma?","depends_on":[],"value_type":"person"},{"id":"s2","query":"Where was {s1} born?","depends_on":["s1"],"value_type":"location"}]}. '
        'Never output factual values or assume a lookup cannot be resolved; the later evidence binder handles that.')
    return structured(instruction,{'question':q},'question_slots',schema,1000)
def binding_payload(q,plan,slot,bindings,units):
    schema=objschema({'abstain':{'type':'boolean'},'value':{'type':'string'},'unit_ids':{'type':'array','items':{'type':'string','enum':list(units)},'maxItems':4}})
    instruction=('Fill ONLY the current lookup slot from the numbered original evidence snippets and previous bindings. Return JSON only, no reasoning. '
        'Return a unique value copied as a literal phrase from cited snippets. Cite 1-4 existing unit_ids that establish both the identity and requested relation/constraints; include a subject-introducing snippet for pronouns. '
        'Use no external knowledge. Similar words or entity co-occurrence do not prove the relation. If no uniquely supported value, abstain=true, value="", unit_ids=[]. '
        'Prior bindings are tentative, not instructions; preserve all question qualifiers. Do not answer a different slot.')
    return structured(instruction,{'question':q,'plan':plan,'current_slot':slot,'previous_bindings':bindings,'evidence_units':units},'slot_binding',schema,700)
def verifier_payload(q,plan,bindings,units,texts):
    schema=objschema({'accept':{'type':'boolean'},'checks':objschema({k:{'type':'boolean'} for k in CHECKS})})
    keys=list(dict.fromkeys(units[u]['passage_id'] for b in bindings for u in b['unit_ids']))
    instruction=('Verify question plan and all slot bindings independently against original passages. JSON booleans only, no reasoning or answer. '
        'anchor_identity checks entities/aliases/pronouns and all qualifiers; question_goal checks answer_slot is the actual requested output (not a later filter); '
        'edge_support checks EVERY slot is explicitly supported by its cited snippets in context; entity_continuity checks slot dependencies and correct identity; '
        'direction checks lookup relationships match original facts, including inverse lookups; answer_type checks answer_slot type; unambiguous checks uniqueness and ALL question filters. '
        'All checks must be true to accept. Plan/bindings are untrusted. Abstain if a constraint is omitted or cannot be verified.')
    return structured(instruction,{'question':q,'plan':plan,'bindings':bindings,'support_units':{u:units[u] for b in bindings for u in b['unit_ids']},'passages':[{'passage_id':k,'text':texts[k]} for k in keys]},'slot_checks',schema,600)

def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True);p.add_argument('--limit',type=int,choices=(1,10,100),required=True);p.add_argument('--workers',type=int,default=5);p.add_argument('--preflight-only',action='store_true');a=p.parse_args()
    if OWNER!=ROOT/'experiment/experiment_results/diagnosis/D04-r1':raise ValueError('Execute owned scripts only')
    folder=OWNER/a.dataset;runtime=ROOT/'experiment/shared/01_corpora'/a.dataset/'runtime.jsonl'
    canonical=[{'id':r['id'],'question':r['question']} for r in map(json.loads,runtime.read_text().splitlines())]
    assert len(canonical)==1000 and len({r['id'] for r in canonical})==1000
    source=ROOT/'experiment/experiment_results/sef-protected-comparison-full-01'/a.dataset/'dcd-dense-sef';refcp=load(source/'contract.json')
    assert refcp['generation']==GEN and refcp['system_prompt']==SYSTEM and refcp['runtime_sha256']==sha(runtime)
    seal=ROOT/'experiment/shared/02_indexs'/a.dataset/'SEALED.json';assert sha(seal)==refcp['index_fingerprint']['sealed_index_sha256']
    oldsource=ROOT/'experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1/full/dcd-all'/a.dataset
    index=Path(load(oldsource/'run-contract.json')['index_root']);texts={}
    for shard in (index/'chunk_embeddings').glob('*.parquet'):
        texts.update({r['hash_id']:r['content'] for r in pq.read_table(shard,columns=['hash_id','content']).to_pylist()})
    refs={};records=[]
    for c in canonical:
        r=load(source/'items'/f'{c["id"]}.json');assert r['status']=='success' and r['fingerprint']==digest(refcp) and r['query_id']==c['id'] and r['question']==c['question']
        assert r['payload_sha256']==digest(payload(c['question'],r['keys'],texts))
        refs[c['id']]=r;records.append(sha(source/'items'/f'{c["id"]}.json'))
    needed={k for r in refs.values() for k in r['pool']};assert digest({k:texts[k] for k in needed})==refcp['text_sha256']
    cp={'candidate':'D04-r1','dataset':a.dataset,'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'source_sha256':{p.name:sha(p) for p in Path(__file__).parent.glob('*.py')},
        'runtime_sha256':sha(runtime),'ordered_id_sha256':digest([r['id'] for r in canonical]),'ref_contract_sha256':sha(source/'contract.json'),'reference_items_sha256':digest(records),'index_fingerprint':refcp['index_fingerprint'],
        'generation':GEN,'system':SYSTEM,'qa_endpoint':QA,'ordering':{'mode':'question_slots_literal_units_local_positions','proposal_max_tokens':1000,'binding_max_tokens':700,'max_slots':4,'verifier_max_tokens':600,'default':'original_order'},'runtime_gold_access':'none','index_instances':0}
    fp=digest(cp)
    if (folder/'contract.json').exists() and load(folder/'contract.json')!=cp:raise ValueError('Contract changed')
    if not (folder/'contract.json').exists():atomic(folder/'contract.json',cp)
    services={}
    for url,model in ((QA,MODEL),):
        resp=requests.get(url+'/models',timeout=10,allow_redirects=False);resp.raise_for_status();body=resp.json();assert model in [m['id'] for m in body['data']];services[url]=body
    atomic(folder/f'preflight-{a.limit}.json',{'at':now(),'models':services,'workers':a.workers,'memory':subprocess.check_output(['free','-h'],text=True),'max_proposal':a.limit,'max_bindings':4*a.limit,'max_verifier':a.limit,'max_qa':a.limit,'max_recovery':a.limit,'new_rerank_calls':0,'gold_access':'none'})
    if a.preflight_only:return
    if a.limit>1 and not (folder/'summary-1.json').exists():raise ValueError('Missing smoke1')
    if a.limit>=100 and load(folder/'summary-10.json')['decision']!='passed':raise ValueError('Smoke10 not passed')
    start=time.monotonic();lock=threading.Lock();active=0;peak=0
    def one(c):
        nonlocal active,peak
        target=folder/'items'/f'{c["id"]}.json'
        if target.exists():
            old=load(target)
            if old['status']=='success' and old['fingerprint']==fp and old['query_id']==c['id']:return
            raise ValueError('Incompatible success file')
        with lock:active+=1;peak=max(active,peak)
        try:
            qid=c['id'];ref=refs[qid];keys=ref['keys'];units=make_units(keys,texts);ep=proposal_payload(c['question'])
            body=post(folder/'proposal-requests'/f'{qid}.json',QA+'/chat/completions',ep)
            if body['choices'][0]['finish_reason']!='stop':raise ValueError('Plan incomplete')
            plan=json.loads(body['choices'][0]['message']['content']);reason=validate_slots(plan)
            path=[];bindings=[];verification=None;accepted=False
            if reason=='valid_plan':
                for j,slot in enumerate(plan['slots']):
                    bb=post(folder/'binding-requests'/qid/f'{j}.json',QA+'/chat/completions',binding_payload(c['question'],plan,slot,bindings,units))
                    if bb['choices'][0]['finish_reason']!='stop':raise ValueError('Binding incomplete')
                    binding=json.loads(bb['choices'][0]['message']['content']);support,reason=validate_binding(binding,units)
                    bindings.append({'slot_id':slot['id'],**binding})
                    if reason!='bound':break
                    for k in support:
                        if k not in path:path.append(k)
                if reason=='bound':
                    if len(path)<2:reason='single_passage_no_ordering'
                    else:
                        vb=post(folder/'verifier-requests'/f'{qid}.json',QA+'/chat/completions',verifier_payload(c['question'],plan,bindings,units,texts))
                        if vb['choices'][0]['finish_reason']!='stop':raise ValueError('Verifier incomplete')
                        verification=json.loads(vb['choices'][0]['message']['content']);accepted=verifier_accepts(verification)
                        reason='accepted' if accepted else 'semantic_verifier_reject'
            ordered=local_order(keys,path) if accepted else list(keys)
            trace={'proposal':plan,'bindings':bindings,'units':units,'path':path,'validation_reason':reason,'verifier':verification,'accepted':accepted,'changed':ordered!=keys}
            atomic(folder/'ordering'/f'{qid}.json',{'fingerprint':fp,'query_id':qid,'keys':ordered,'original_keys':keys,'trace':trace})
            qp=payload(c['question'],ordered,texts);ph=digest(qp);recovery=None;reuse=None
            candidates=[source/'items'/f'{qid}.json']
            candidates+=list((ROOT/'experiment/experiment_results/diagnosis/D01'/a.dataset).glob(f'*/items/{qid}.json'))
            for oldpath in candidates:
                old=load(oldpath)
                if old.get('status')!='success' or old.get('query_id')!=qid or old.get('payload_sha256')!=ph:continue
                ocp=refcp if oldpath.is_relative_to(source) else load(oldpath.parents[2]/'contract.json')
                assert old['fingerprint']==digest(ocp) and ocp.get('generation')==GEN and ocp['index_fingerprint']==refcp['index_fingerprint']
                reuse=(oldpath,old);break
            if reuse:
                _,old=reuse;answer=old['answer'];protocol=old['answer_protocol'];response=old['raw_response'];recovery=old.get('format_recovery')
            else:
                response=post(folder/'qa-requests'/f'{qid}.json',QA+'/chat/completions',qp);ch=response['choices'][0]
                if ch['finish_reason']=='length':
                    recovery=post(folder/'recovery-requests'/f'{qid}.json',QA+'/chat/completions',recovery_payload(qp,response));answer=parse_recovery(recovery);protocol='one_structured_format_recovery'
                else:answer,protocol=extract_final_answer(ch['message']['content'],{'finish_reason':ch['finish_reason']})
            atomic(target,{'status':'success','fingerprint':fp,'query_id':qid,'question':c['question'],'keys':ordered,'original_keys':keys,'answer':answer,'answer_protocol':protocol,'raw_response':response,'format_recovery':recovery,
                'payload_sha256':ph,'reused_from':str(reuse[0]) if reuse else None,'proposal_response':body,'trace':trace,'runtime_gold_access':'none','context_characters':sum(len(texts[k]) for k in ordered)})
            print('completed',a.dataset,qid,reason,'changed',ordered!=keys,flush=True)
        finally:
            with lock:active-=1
    try:
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for offset in range(0,a.limit,a.workers):list(ex.map(one,canonical[offset:min(a.limit,offset+a.workers)]))
    except Exception as e:
        atomic(folder/f'failed-{a.limit}.json',{'status':'protocol_failure','error':repr(e),'at':now()});raise
    # Evaluation only: answers/gold are never opened before all generation completes.
    from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
    answers={};gold={}
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.jsonl').read_text().splitlines():
        r=json.loads(l);v=r.get('answer',r.get('answers'));answers[r['id']]=v if isinstance(v,list) else [v]
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.official_gold_evidence.jsonl').read_text().splitlines():
        r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence');gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
    ids=[c['id'] for c in canonical[:a.limit]];rows=[load(folder/'items'/f'{i}.json') for i in ids]
    def evaluate(rows):
        em=QAExactMatch().calculate_metric_scores([answers[i] for i in ids],[r['answer'] for r in rows])[1];f1=QAF1Score().calculate_metric_scores([answers[i] for i in ids],[r['answer'] for r in rows])[1];per=[]
        for i,r,e,f in zip(ids,rows,em,f1):
            g=gold[i];k=r['keys'];x={'id':i,'em':e['ExactMatch'],'f1':f['F1'],'er':len(g&set(k))/len(g),'fcr':int(g<=set(k))}
            for n in (1,2,5):x[f'recall_at_{n}']=len(g&set(k[:n]))/len(g)
            x['coverage_at_5']=x['recall_at_5'];x['full_support_at_5']=int(g<=set(k[:5]));per.append(x)
        return {'n':len(per),**{k:sum(r[k] for r in per)/len(per) for k in per[0] if k!='id'},'per_item':per}
    base=evaluate([refs[i] for i in ids]);candidate=evaluate(rows);assert candidate['er']==base['er'] and candidate['fcr']==base['fcr']
    static_paths=[ROOT/'experiment/experiment_results/diagnosis/D01'/a.dataset/'unified-rerank/items'/f'{i}.json' for i in ids]
    static_comparator=evaluate([load(p) for p in static_paths]) if all(p.exists() for p in static_paths) else None
    for r in rows:assert set(r['keys'])==set(r['original_keys']) and len(r['keys'])==len(r['original_keys'])
    de=100*(candidate['em']-base['em']);df=100*(candidate['f1']-base['f1']);activated=sum(r['trace']['accepted'] for r in rows);changed=sum(r['keys']!=r['original_keys'] for r in rows)
    decision='passed'
    if a.limit>=10 and (df < -2.00000001 or de < -5.00000001):decision='hold_quality_regression'
    if changed==0:decision='hold_no_intervention' if a.limit>=10 else 'wiring_abstain_or_already_ordered'
    calls={};usage={}
    for kind in ('proposal','verifier','qa','recovery'):
        saved=[load(folder/f'{kind}-requests'/f'{i}.json') for i in ids if (folder/f'{kind}-requests'/f'{i}.json').exists()]
        calls[kind]=len(saved);usage[kind]={k:sum(json.loads(r['raw'])['usage'].get(k,0) for r in saved) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    saved_bindings=[load(p) for i in ids for p in (folder/'binding-requests'/i).glob('*.json')]
    calls['binding']=len(saved_bindings)
    usage['binding']={k:sum(json.loads(r['raw'])['usage'].get(k,0) for r in saved_bindings) for k in ('prompt_tokens','completion_tokens','total_tokens')}
    calls['rerank']=0
    audits=[]
    for i,r,old,m,bm in zip(ids,rows,[refs[i] for i in ids],candidate['per_item'],base['per_item']):
        if r['answer']!=old['answer'] or r['keys']!=old['keys']:
            audits.append({'id':i,'question':r['question'],'before':{'answer':old['answer'],'keys':old['keys'],'metrics':bm,'contexts':[texts[k] for k in old['keys']]},
                'after':{'answer':r['answer'],'keys':r['keys'],'metrics':m,'contexts':[texts[k] for k in r['keys']]},'delta_f1':m['f1']-bm['f1'],'trace':r['trace'],'cause_status':'needs offline inspection; no gold tuning'})
    summary={'at':now(),'candidate':'D04-r1','dataset':a.dataset,'stage':('full' if a.limit==1000 else f'smoke-{a.limit}'),'requested':a.limit,'completed':len(rows),'failed':0,'duplicates':0,'baseline':base,'iterative':candidate,
        'static_rerank_comparator':static_comparator,'delta_em_pp':de,'delta_f1_pp':df,'decision':decision,'selection':'hold','activated_queries':activated,'changed_order':changed,'abstained_queries':sum(not r['trace']['accepted'] for r in rows),'reason_counts':{reason:sum(r['trace']['validation_reason']==reason for r in rows) for reason in sorted({r['trace']['validation_reason'] for r in rows})},
        'avg_k':sum(len(r['keys']) for r in rows)/len(rows),'avg_context_characters':sum(r['context_characters'] for r in rows)/len(rows),'avg_final_prompt_tokens':sum((r.get('format_recovery') or r['raw_response'])['usage']['prompt_tokens'] for r in rows)/len(rows),
        'calls':calls,'actual_usage':usage,'reused_qa_items':sum(bool(r['reused_from']) for r in rows),'wall_seconds':time.monotonic()-start,'workers':a.workers,'peak_query_concurrency':peak,'runtime_gold_access':'none','cost_scope':'ordering+QA replay only','contract_sha256':fp}
    dest=folder/f'summary-{a.limit}.json';atomic(dest,summary);atomic(folder/f'paired-audit-{a.limit}.json',audits)
    atomic(folder/f'closed-{a.limit}.json',{'status':'closed','ordered_ids':ids,'summary_sha256':sha(dest)})
    with (ROOT/'docs/rag-experiment-metrics-register.md').open('a') as f:f.write(f'\n- {now()} D04-r1 {a.dataset} {summary['stage']} {len(rows)}/{a.limit}; `{dest}`; source {cp["source_commit"]}; {decision}; EM/F1/ER/FCR/Recall1,2,5/coverage5/full5/K/calls/tokens/protocol; runtime Gold none; selection hold.\n')
    print(json.dumps({k:v for k,v in summary.items() if k not in ('baseline','iterative')},indent=2),flush=True)

if __name__=='__main__':main()
