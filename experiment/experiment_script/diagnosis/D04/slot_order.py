"""Question slots and literal support IDs, independent of relation traversal."""
import re,unicodedata
CHECKS=('anchor_identity','question_goal','edge_support','entity_continuity','direction','answer_type','unambiguous')
def norm(s):return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',s).casefold()))
def present(s,t):return bool(norm(s)) and (' '+norm(s)+' ') in (' '+norm(t)+' ')
def make_units(keys,texts):
    units={}
    for p,k in enumerate(keys):
        # Lossless text snippets for citation; QA always receives unchanged passages.
        chunks=[x for x in re.split(r'(?<=[.!?])\s+|\n+',texts[k]) if x.strip()]
        for j,chunk in enumerate(chunks):units[f'P{p}S{j}']={'passage_id':k,'text':chunk}
    return units

def validate_slots(plan):
    if plan['abstain']:return 'plan_abstain'
    slots=plan['slots'];seen=[]
    if not 1<=len(slots)<=4:return 'invalid_slot_count'
    for s in slots:
        if not s['id'] or s['id'] in seen or not s['query'].strip():return 'invalid_slot'
        if any(d not in seen for d in s['depends_on']):return 'forward_or_missing_dependency'
        seen.append(s['id'])
    if plan['answer_slot'] not in seen:return 'missing_answer_slot'
    return 'valid_plan'
def validate_binding(b,units):
    if b['abstain']:return [],'binding_abstain'
    if not b['unit_ids'] or len(set(b['unit_ids']))!=len(b['unit_ids']):return [],'empty_or_duplicate_support'
    if any(u not in units for u in b['unit_ids']):return [],'unknown_unit'
    support=' '.join(units[u]['text'] for u in b['unit_ids'])
    if not present(b['value'],support):return [],'value_not_grounded'
    keys=list(dict.fromkeys(units[u]['passage_id'] for u in b['unit_ids']))
    return keys,'bound'
def verifier_accepts(v):return v.get('accept') is True and set(v.get('checks',{}))==set(CHECKS) and all(v['checks'][k] is True for k in CHECKS)
def local_order(keys,path):
    if not path or len(path)!=len(set(path)) or not set(path)<=set(keys):raise ValueError('Invalid supporting passage order')
    positions=[i for i,k in enumerate(keys) if k in set(path)];out=list(keys)
    for i,k in zip(positions,path):out[i]=k
    assert len(out)==len(keys) and set(out)==set(keys)
    assert all(out[i]==k for i,k in enumerate(keys) if k not in set(path))
    return out
