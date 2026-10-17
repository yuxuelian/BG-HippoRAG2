"""Conservative static flags, never rewrite or reject a valid cached plan using Gold."""
import re
from .offline_decomposition import validate_decomposition

def audit_plan(question, subquestions):
    if not validate_decomposition(subquestions, question):
        return ['invalid_array']
    flags=[]
    if len(subquestions)==4:flags.append('maximum_steps_review_redundancy')
    for index,subquestion in enumerate(subquestions):
        if index>0 and re.search(r'\b(that|those|their|identified|obtained)\b',subquestion,re.I) and not re.search(r'\b(subquestion\s+\d+|person|city|film|company|work|date|values|classifications|roads)\b',subquestion,re.I):
            flags.append(f'possible_ambiguous_reference:{index+1}')
        if re.match(r'^(is|are|was|were|did|does|do)\b',subquestion,re.I) and not re.match(r'^(is|are|was|were|did|does|do)\b',question,re.I):
            flags.append(f'verification_not_target_answer:{index+1}')
    return flags
