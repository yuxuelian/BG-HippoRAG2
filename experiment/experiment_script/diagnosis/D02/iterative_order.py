"""Gold-blind grounded-relation frontier and rank fusion; no model loading."""
import re
import unicodedata


def norm(text):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',text).casefold()))


def validate_facts(obj, keys, texts):
    if not isinstance(obj,dict) or set(obj)!={'facts'} or not isinstance(obj['facts'],list):
        raise ValueError('Invalid relation extraction schema')
    valid=[];rejected=[];counts={}
    for f in obj['facts']:
        reason=None
        if not isinstance(f,dict) or set(f)!={'passage_id','subject','relation','object','quote'}:reason='bad_fields'
        elif f['passage_id'] not in keys:reason='unknown_passage'
        elif any(not isinstance(f[k],str) or not f[k].strip() for k in ('subject','relation','object','quote')):reason='empty_fields'
        elif f['quote'] not in texts[f['passage_id']]:reason='ungrounded_quote'
        elif any(f[k].casefold() not in f['quote'].casefold() for k in ('subject','object')):reason='ungrounded_entity'
        # Relation labels may paraphrase, but entity mentions and supporting quote
        # must be literal. This validates grounding, not semantic entailment.
        elif any(len(f[k])>120 for k in ('subject','relation','object')) or len(f['quote'])>700:reason='field_too_long'
        elif counts.get(f['passage_id'],0)>=2:reason='per_passage_cap'
        if reason:rejected.append({'fact':f,'reason':reason});continue
        if f in valid:continue
        counts[f['passage_id']]=counts.get(f['passage_id'],0)+1;valid.append(f)
    return valid,rejected


def frontier(question, ordered, remaining, facts, texts):
    """Only facts from already-selected passages can introduce bridge entities."""
    titles={k:norm(texts[k].split('\n',1)[0]) for k in remaining}
    bodies={k:norm(texts[k]) for k in remaining}
    entities=[];quotes=[]
    available=[f for key in reversed(ordered) for f in facts if f['passage_id']==key]
    for f in available:
        for field in ('object','subject'):
            entity=f[field];e=norm(entity)
            if len(e)<3 or e in [norm(x) for x in entities]:continue
            matches=[k for k,t in titles.items() if e==t or (len(e)>=5 and (e in t or t in e))
                     or (len(e)>=5 and (' '+e+' ') in (' '+bodies[k]+' '))]
            if not matches:continue
            entities.append(entity)
            if f['quote'] not in quotes:quotes.append(f['quote'])
            if len(entities)==3:return entities,quotes[:4]
    return entities,quotes[:4]


def fuse(static, dynamic, remaining):
    """Equal-weight reciprocal rank; stable original-static tie break."""
    base=[k for k in static if k in set(remaining)]
    if set(base)!=set(remaining) or set(dynamic)!=set(remaining) or len(dynamic)!=len(remaining):
        raise ValueError('Incomplete ranking')
    a={k:i+1 for i,k in enumerate(base)};b={k:i+1 for i,k in enumerate(dynamic)}
    return sorted(base,key=lambda k:(-(.5/a[k]+.5/b[k]),a[k]))


def iterative_order(question, keys, texts, facts, rank):
    if not keys or len(keys)!=len(set(keys)):raise ValueError('Invalid selected pool')
    static=rank(question,keys,'static')
    if len(static)!=len(keys) or set(static)!=set(keys):raise ValueError('Invalid static ranking')
    ordered=[static[0]];trace=[{'step':0,'selected':static[0],'static':static}]
    while len(ordered)<len(keys):
        remaining=[k for k in static if k not in set(ordered)]
        entities,quotes=frontier(question,ordered,remaining,facts,texts)
        query=None
        if entities and len(remaining)>1:
            query=question+'\nBridge entities supported by selected evidence: '+ '; '.join(entities)+'\nSelected evidence quotations:\n'+'\n'.join(quotes)
            dynamic=rank(query,remaining,f'step-{len(ordered):02d}')
            combined=fuse(static,dynamic,remaining);activation=True
        else:
            dynamic=[];combined=remaining;activation=False
        key=combined[0]
        trace.append({'step':len(ordered),'selected_prefix':list(ordered),'remaining':remaining,'frontier_entities':entities,
                      'grounded_quotes':quotes,'conditional_query':query,'dynamic_rank':dynamic,'fused_rank':combined,
                      'selected':key,'activated':activation,'no_frontier':not entities})
        ordered.append(key)
    assert set(ordered)==set(keys) and len(ordered)==len(keys)
    return ordered,trace
