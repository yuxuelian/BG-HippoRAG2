"""Shared evidence values for Dense and EGR; no filtering or sequential QA."""

class ContextBudgetExceeded(RuntimeError):
    """The rendered request cannot be sent within the declared input budget."""

class RetrievalExhausted(RuntimeError):
    """Requested unseen bridge passages cannot be supplied from the Native pool."""

from dataclasses import dataclass,field
import re
@dataclass
class Passage:
    id:str
    text:str
    sources:list[dict]=field(default_factory=list)
def merge_passages(*branches):
    result={}
    for branch in branches:
        for p in branch:
            if p.id in result and result[p.id].text!=p.text:raise ValueError('conflicting evidence ID')
            if p.id not in result:result[p.id]=Passage(p.id,p.text,list(p.sources))
            else:
                for source in p.sources:
                    if source not in result[p.id].sources:result[p.id].sources.append(source)
    return list(result.values())
def seed_key(seed):return ' '.join(re.findall(r'\w+',seed.casefold()))
