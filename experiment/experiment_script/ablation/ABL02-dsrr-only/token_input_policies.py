"""Pure, Gold-free input policies for sequential token candidates.
These helpers are not active until a separately frozen runner enables a policy.
"""
import re

def seed_state(data):
    """Keep dependency answers/IDs and failure state, not full passage texts."""
    return {k:v for k,v in data.items() if k != 'context_all'}

def terms(text):
    return set(re.findall(r'[a-z0-9]+',text.lower()))

def subquestion_working_set(data, keep=5):
    """Keep dependency provenance plus highest lexical-overlap passages.
    A caller must retry from the original full pool after abstention. No
    truncation of passage text, no Gold fields, no change to evidence storage.
    """
    passages=data.get('context_all',[])
    anchors={i for h in data.get('completed_qa',[]) for i in h.get('evidence_ids',[])}
    query=terms(data.get('current_question',''))
    ranked=sorted(range(len(passages)),key=lambda i:(-len(query & terms(passages[i]['text'])),i))
    chosen=set(ranked[:keep])|{i for i,p in enumerate(passages) if p['passage_id'] in anchors}
    return {**data,'context_all':[p for i,p in enumerate(passages) if i in chosen]}

def final_support_set(data):
    """Only referenced ORIGINAL passages; empty references retain full pool."""
    anchors={i for h in data.get('completed_qa',[]) for i in h.get('evidence_ids',[])}
    kept=[p for p in data.get('context_all',[]) if p['passage_id'] in anchors]
    return {**data,'context_all':kept or data.get('context_all',[])}
