"""DSRR-internal plan checking, not a separate quality component.

Checks structure deterministically and semantic issues through a bounded reviewer.
Model approval is not a correctness guarantee; traces retain original/revised plans.
"""
import json
from .qa_rescue import ProtocolError,object_schema
CHECKS=('entity_identity','qualifiers','comparison_direction','target_type','dependencies','information_gain')
def validate(plan):
    if not isinstance(plan,dict) or set(plan)!={'subquestions'}:return False
    qs=plan['subquestions']
    return isinstance(qs,list) and 1<=len(qs)<=4 and all(isinstance(q,str) and 0<len(q.strip())<=500 for q in qs) and len({q.strip().casefold() for q in qs})==len(qs)

def review_request(question,plan):
    schema=object_schema({'checks':object_schema({k:{'type':'boolean'} for k in CHECKS}),'issue_codes':{'type':'array','items':{'type':'string','enum':list(CHECKS)}}})
    system=('Audit a decomposition against ONLY the original question; do not answer facts. JSON booleans and issue codes only, no reasoning. '
        'entity_identity: entity categories and descriptions preserved; qualifiers: all years/version/time/negation constraints preserved; '
        'comparison_direction: earlier/later/older/younger directions and compared objects preserved; target_type: output asks the originally requested entity/attribute, not an intermediate constraint; '
        'dependencies: later questions refer consistently to prior results without guessed factual values; information_gain: no tautological subquestion repeating known inputs. '
        'Accept missing explicit final synthesis if the runner appends the original question. Do not require a fixed hop count. Unknown answers are not defects.')
    return [{'role':'system','content':system},{'role':'user','content':json.dumps({'question':question,'plan':plan},ensure_ascii=False)}],schema

def accepted(review):
    if not isinstance(review,dict) or set(review)!={'checks','issue_codes'} or set(review['checks'])!=set(CHECKS):raise ProtocolError('Invalid plan review schema')
    if any(type(v)is not bool for v in review['checks'].values()) or not isinstance(review['issue_codes'],list) or any(x not in CHECKS for x in review['issue_codes']):raise ProtocolError('Invalid plan review values')
    return all(review['checks'].values()) and not review['issue_codes']

def repair_request(question,plan,review):
    schema=object_schema({'subquestions':{'type':'array','items':{'type':'string'},'minItems':1,'maxItems':4}})
    system=('Repair the decomposition using ONLY original question and review issue codes. Return 1-4 executable subquestions as JSON. '
        'Do not invent factual entities/answers. Preserve all qualifiers, negation, comparison direction and requested output type. '
        'Remove tautological steps; reference prior answers by subquestion number. No reasoning, explanations or factual answers. '
        'Do not change the original task to make it easier. Runner appends original question as final step.')
    return [{'role':'system','content':system},{'role':'user','content':json.dumps({'question':question,'plan':plan,'review':review},ensure_ascii=False)}],schema
