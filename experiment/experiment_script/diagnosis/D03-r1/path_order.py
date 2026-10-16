"""Literal grounding plus explicit fact/traversal direction and anchor binding."""
import re,unicodedata
CHECKS=('anchor_identity','question_goal','edge_support','entity_continuity','direction','answer_type','unambiguous')
def norm(s):return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',s).casefold()))
def present(s,text):return bool(norm(s)) and (' '+norm(s)+' ') in (' '+norm(text)+' ')
def endpoints(e):
    return (e['subject'],e['object']) if e['traverse']=='forward' else (e['object'],e['subject'])
def validate_plan(plan,question,keys,texts):
    if plan['abstain']:return [],'proposal_abstain'
    edges=plan['edges'];binding=plan['binding']
    if not 2<=len(edges)<=4:return [],'invalid_hop_count'
    if not present(plan['anchor'],question) or not present(plan['goal_phrase'],question):return [],'question_anchor_or_goal_ungrounded'
    if binding['passage_id'] not in keys or not binding['quotes']:return [],'binding_missing'
    if any(not q or q not in texts[binding['passage_id']] for q in binding['quotes']):return [],'binding_quote_not_literal'
    if not present(binding['entity'],' '.join(binding['quotes'])):return [],'binding_entity_not_supported'
    previous=binding['entity'];seen={norm(previous)};order=[binding['passage_id']]
    for e in edges:
        if e['passage_id'] not in keys:return [],'unknown_passage'
        if e['traverse'] not in ('forward','reverse'):return [],'invalid_traversal'
        if not e['quotes'] or len(e['quotes'])>3:return [],'missing_support'
        if any(not q or q not in texts[e['passage_id']] for q in e['quotes']):return [],'quote_not_literal'
        support=' '.join(e['quotes'])
        if not present(e['subject'],support) or not present(e['object'],support):return [],'entity_not_supported'
        if not e['relation'].strip():return [],'empty_relation'
        start,end=endpoints(e)
        if norm(start)!=norm(previous):return [],'broken_entity_binding'
        if norm(end) in seen:return [],'cyclic_entity'
        seen.add(norm(end));previous=end
        if e['passage_id'] not in order:order.append(e['passage_id'])
    if len(order)<2:return [],'single_passage_no_ordering'
    return order,'structurally_valid'
def verifier_accepts(v):return v.get('accept') is True and set(v.get('checks',{}))==set(CHECKS) and all(v['checks'][k] is True for k in CHECKS)
def local_order(keys,path):
    if not path or len(path)!=len(set(path)) or not set(path)<=set(keys):raise ValueError('Invalid path')
    positions=[i for i,k in enumerate(keys) if k in set(path)];out=list(keys)
    for i,k in zip(positions,path):out[i]=k
    assert len(out)==len(keys) and set(out)==set(keys)
    assert all(out[i]==k for i,k in enumerate(keys) if k not in set(path))
    return out
