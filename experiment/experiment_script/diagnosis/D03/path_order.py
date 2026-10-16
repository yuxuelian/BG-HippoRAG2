"""Conservative structural path checks; semantic reliability needs verifier/audit."""
import re,unicodedata
CHECKS=('anchor_identity','question_goal','edge_support','entity_continuity','direction','answer_type','unambiguous')
def norm(s):return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',s).casefold()))
def present(s,text):return bool(norm(s)) and (' '+norm(s)+' ') in (' '+norm(text)+' ')
def validate_plan(plan,question,keys,texts):
    if plan['abstain']:return [],'proposal_abstain'
    edges=plan['edges']
    if not 2<=len(edges)<=4:return [],'invalid_hop_count'
    if not present(plan['anchor'],question) or not present(plan['goal_phrase'],question):return [],'question_anchor_or_goal_ungrounded'
    if not edges or norm(edges[0]['subject'])!=norm(plan['anchor']):return [],'first_subject_not_anchor'
    seen={norm(plan['anchor'])};order=[]
    for i,e in enumerate(edges):
        if e['passage_id'] not in keys:return [],'unknown_passage'
        if not e['quotes'] or len(e['quotes'])>3:return [],'missing_support'
        if any(not q or q not in texts[e['passage_id']] for q in e['quotes']):return [],'quote_not_literal'
        support=' '.join(e['quotes'])
        if not present(e['subject'],support) or not present(e['object'],support):return [],'entity_not_supported'
        if not e['relation'].strip():return [],'empty_relation'
        if i and norm(e['subject'])!=norm(edges[i-1]['object']):return [],'broken_entity_binding'
        if norm(e['object']) in seen:return [],'cyclic_entity'
        seen.add(norm(e['object']))
        if e['passage_id'] not in order:order.append(e['passage_id'])
    if len(order)<2:return [],'single_passage_no_ordering'
    return order,'structurally_valid'
def verifier_accepts(v):
    return v.get('accept') is True and set(v.get('checks',{}))==set(CHECKS) and all(v['checks'][k] is True for k in CHECKS)
def local_order(keys,path):
    if not path or len(path)!=len(set(path)) or not set(path)<=set(keys):raise ValueError('Invalid path passage order')
    positions=[i for i,k in enumerate(keys) if k in set(path)];out=list(keys)
    for i,k in zip(positions,path):out[i]=k
    assert len(out)==len(keys) and set(out)==set(keys)
    assert all(out[i]==k for i,k in enumerate(keys) if k not in set(path))
    return out
