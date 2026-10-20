"""Gold-free routing, not a proof of entailment or answer correctness."""
import re
import unicodedata
from dataclasses import dataclass,asdict

def normalize(text):
    text=unicodedata.normalize('NFKC',str(text)).casefold()
    return ' '.join(''.join(c if c.isalnum() or c.isspace() else ' ' for c in text).split())

def is_boolean_question(question):
    return bool(re.match(r'^\s*(?:is|are|was|were|do|does|did|has|have|had|can|could|will|would|should|must)\b',question,re.I))

@dataclass(frozen=True)
class GateDecision:
    route_to_repair:bool
    reason:str
    normalized_answer:str
    matched_context_indices:tuple
    lexical_check_applicable:bool
    def to_dict(self):return asdict(self)

def decide(question,answer,contexts):
    if len(contexts)<5:raise ValueError('gate requires Native5 before optional Dense additions')
    ans=normalize(answer)
    if not ans or ans in ('unknown','cannot be determined','cannot be determined from the provided text','cannot be determined from the text'):
        return GateDecision(True,'empty_or_explicit_abstention',ans,(),True)
    if ans in ('yes','no','true','false'):
        if is_boolean_question(question):return GateDecision(False,'boolean_nonextractive_exemption_unverified',ans,(),False)
        return GateDecision(True,'boolean_answer_to_nonboolean_question',ans,(),True)
    hits=tuple(i for i,text in enumerate(contexts) if ans in normalize(text))
    return GateDecision(not bool(hits),'answer_span_found_not_entailment' if hits else 'answer_span_absent',ans,hits,True)

def run_grounded_gate(question,contexts,baseline_call,repair_call):
    """Callbacks own native QA and complete EGR+verification, unchanged.
    Baseline is called once. EGR callback is never invoked on bypass.
    """
    baseline=baseline_call();decision=decide(question,baseline['answer'],contexts)
    result=repair_call() if decision.route_to_repair else baseline
    return {**result,'grounded_gate':decision.to_dict(),'baseline_answer':baseline['answer']}
