"""Conservative training-only false-negative exclusions; not a semantic oracle."""
import re
import unicodedata


def tokens(text):
    text=unicodedata.normalize('NFKC',text).casefold()
    return re.findall(r'\w+',text,flags=re.UNICODE)


def contains_sequence(haystack,needle):
    return bool(needle) and any(haystack[i:i+len(needle)]==needle for i in range(len(haystack)-len(needle)+1))


def rejection_reason(context,gold_contexts,answer_aliases):
    candidate=tokens(context)
    # yes/no are labels of comparison tasks, not useful answer-entity exclusions.
    for alias in answer_aliases:
        term=tokens(alias)
        if not term or term in (['yes'],['no'],['true'],['false'],['unknown']):continue
        if contains_sequence(candidate,term):return 'source_answer_or_alias_present'
    body=tokens(context.split('\n',1)[-1])
    cand=set(zip(body,body[1:],body[2:]))
    for gold in gold_contexts:
        other=tokens(gold.split('\n',1)[-1]);reference=set(zip(other,other[1:],other[2:]))
        if min(len(cand),len(reference))>=10:
            overlap=len(cand&reference)/min(len(cand),len(reference))
            if overlap>=0.6:return 'gold_near_duplicate_trigram_containment'
    return None
