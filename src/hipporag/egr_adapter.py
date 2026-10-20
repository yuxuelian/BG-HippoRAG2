"""EGR-only integration; native mode never imports this adapter."""
import json
import httpx
from .egr_chain import EvidenceChainRepairRunner
from .egr_verifier import verify_answer
from .evidence import Passage, RetrievalExhausted, ContextBudgetExceeded
from .utils.misc_utils import compute_mdhash_id
from .thinking_config import component_generation_body

def run_chain(rag,solution,selected):
    cfg=rag.global_config;plans=cfg.egr_subqueries.get(solution.question)
    if not plans:raise ValueError('missing precomputed question-only subqueries')
    initial=[Passage(compute_mdhash_id(t,prefix='chunk-'),t) for t in selected]
    events=[];usage=[]
    with httpx.Client(timeout=240,follow_redirects=False) as client:
        def judge(messages):
            response=client.post(cfg.qa_tokenizer_url,json={'model':cfg.llm_name,'messages':messages,'add_generation_prompt':True,'chat_template_kwargs':component_generation_body(cfg.llm_extra_body,'EGR')['chat_template_kwargs']});response.raise_for_status();n=response.json()['count']
            if n>cfg.qa_input_token_limit or n+cfg.egr_answer_tokens>cfg.qa_context_window:raise ContextBudgetExceeded(f'EGR context budget exceeded: {n} tokens')
            text,meta,hit=rag.qa_llm.infer(messages,temperature=0,max_tokens=cfg.egr_answer_tokens,extra_body=component_generation_body(cfg.llm_extra_body,'EGR'))
            usage.append({**meta,'cache_hit':hit})
            return ('TRUNCATED_OUTPUT' if meta.get('finish_reason') not in (None,'stop') else text),meta
        def retrieve(seed,k,round_number,existing):
            sol=rag.retrieve([seed],num_to_retrieve=30)[0]
            candidates=[Passage(compute_mdhash_id(t,prefix='chunk-'),t) for t in sol.docs]
            result=[];seen=set(existing)
            for p in candidates:
                if p.id not in seen:result.append(p);seen.add(p.id)
                if len(result)==k:break
            if len(result)!=k:raise RetrievalExhausted(f'unseen Native pool exhausted: {len(result)} of {k}')
            return result
        result=EvidenceChainRepairRunner(judge,retrieve,events.append).run(solution.question,plans,initial)
        try:
            result=verify_answer(solution.question,plans,result,judge,events)
        except ContextBudgetExceeded:
            events.append({'kind':'verification_context_budget_exceeded','preserved_answer':result['answer']})
    solution.answer=result['answer'];solution.docs=[p.text for p in result['context']];solution.doc_scores=None
    solution.qa_trace={'mode':'egr','status':result['status'],'events':events,'usage':usage,'rescue_rounds':result['rescue_rounds']}
    return solution,json.dumps(solution.qa_trace,ensure_ascii=False),{'egr':solution.qa_trace}


def run_egr(rag, solution):
    """Native answer first; lexical evidence gate controls chain invocation."""
    from .egr_gate import decide
    from .utils.misc_utils import QuerySolution
    selected=rag._get_qa_passages(solution) if rag.global_config.dense_enabled else solution.docs[:5]
    native=QuerySolution(question=solution.question,docs=list(selected))
    answered,raw,metadata=rag._native_qa([native])
    decision=decide(solution.question,answered[0].answer,selected)
    if not decision.route_to_repair:
        solution.answer=answered[0].answer
        return solution,raw[0],{**metadata[0],'egr_gate':decision.to_dict(),'egr_chain_called':False}
    repaired,response,meta=run_chain(rag,solution,selected)
    meta.update(egr_gate=decision.to_dict(),native_answer=answered[0].answer,native_metadata=metadata[0],egr_chain_called=True)
    return repaired,response,meta
