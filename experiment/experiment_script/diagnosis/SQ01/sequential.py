"""Structured plan/history helpers, model-free protocol checks."""
import re

def validate_plan(obj,original):
    if set(obj)!={'subquestions'} or not isinstance(obj['subquestions'],list):raise ValueError('Invalid plan schema')
    qs=obj['subquestions']
    if not 2<=len(qs)<=4 or any(not isinstance(q,str) or not q.strip() or len(q)>500 for q in qs):return [],'invalid_subquestions'
    cleaned=[q.strip() for q in qs]
    if len(set(q.casefold() for q in cleaned))!=len(cleaned):return [],'duplicate_subquestions'
    if any(q.casefold()==original.strip().casefold() for q in cleaned):return [],'premature_original_question'
    return cleaned+[original],'valid'

def validate_step(obj,allowed):
    if set(obj)!={'answerable','answer','evidence_ids'} or type(obj['answerable'])is not bool or not isinstance(obj['evidence_ids'],list):raise ValueError('Invalid step schema')
    if not obj['answerable']:return 'unanswerable'
    answer=obj['answer']
    if not isinstance(answer,str) or not answer.strip() or len(answer)>512 or len(answer.split())>40 or '\n' in answer:return 'invalid_answer'
    if re.search(r'<\s*/?\s*think|(?:^|\n)(?:Thought|Analysis|Reasoning):',answer,re.I):return 'reasoning_in_answer'
    if not obj['evidence_ids'] or len(set(obj['evidence_ids']))!=len(obj['evidence_ids']) or not set(obj['evidence_ids'])<=set(allowed):return 'invalid_evidence_ids'
    return 'valid'
