"""Opt-in JCR adapter; baseline never imports this module."""
from .joint_chain_repair_grounded import GroundedJointChainRepairRunner
from .qa_rescue_adapter import HippoRescueAdapter
from .qa_rescue import Passage
from .utils.misc_utils import compute_mdhash_id


def run_jcr(rag,solution):
    cfg=rag.global_config
    plans=cfg.jcr_subqueries.get(solution.question)
    if not plans:raise ValueError('JCR requires precomputed question-only subqueries for each question')
    initial=[Passage(compute_mdhash_id(t,prefix='chunk-'),t) for t in solution.docs[:5]]
    adapter=HippoRescueAdapter(rag);events=[];usage=[]
    try:
        def judge(messages):
            n=adapter.token_count(messages)
            if n>cfg.qa_input_token_limit or n+cfg.rescue_answer_tokens>cfg.qa_context_window:raise ValueError('JCR context budget exceeded')
            text,meta=adapter.llm(messages,None,cfg.rescue_answer_tokens)
            if meta.get('finish_reason') not in (None,'stop'):raise ValueError('JCR incomplete generation')
            usage.append(meta);return text,meta
        def retrieve(seed,k,round_number,existing):
            native,_=adapter.branches(seed,30,0,round_number)
            selected=[p for p in native if p.id not in existing][:k]
            if len(selected)!=k:raise ValueError('JCR unseen candidate pool exhausted')
            return selected
        result=GroundedJointChainRepairRunner(judge,retrieve,events.append).run(solution.question,plans,initial)
        solution.answer=result['answer'];solution.docs=[p.text for p in result['context']];solution.doc_scores=None
        solution.qa_trace={'mode':'jcr','status':result['status'],'events':events,'usage':usage,'rescue_rounds':result['rescue_rounds']}
        return solution, __import__('json').dumps(solution.qa_trace,ensure_ascii=False),{'jcr':solution.qa_trace}
    finally:adapter.close()
