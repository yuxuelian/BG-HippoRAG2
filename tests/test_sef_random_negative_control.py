"""Synthetic random-negative control invariants, no real corpus or inference."""
import sys,importlib.util
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'SEF/ft_script'))
spec=importlib.util.spec_from_file_location('random_control',Path(__file__).resolve().parents[1]/'SEF/ft_script/09_build_random_negative_control.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
from sef_data_common import text_hash

class Length:
    def fits(self,q,c):return len(c)<100


def test_random_negatives_preserve_exclusions_and_repeatability():
    q={'dataset':'hotpotqa','question_id':'q','question':'Where?','gold_contexts':['Gold\nAlice went to Paris.'],'answer_aliases':['Paris']}
    texts=['Gold\nAnother gold topic.','Own\nOther sentence.','Bad\nParis is a city.','Safe\nOther country.','Safe2\nUnrelated place.']
    pool=[{'dataset':'two_wiki','question_id':str(i),'context':c,'context_hash':text_hash(c),'context_id':str(i)} for i,c in enumerate(texts)]
    pool[1]['dataset']='hotpotqa';pool[1]['question_id']='q'
    a,_=m.sample_negatives(q,pool,2,42,Length());b,_=m.sample_negatives(q,pool,2,42,Length())
    assert a==b and {x['context_id'] for x in a}=={'3','4'}


def test_insufficient_pool_fails_without_cutting_query():
    q={'dataset':'hotpotqa','question_id':'q','question':'Where?','gold_contexts':['Gold\nParis.'],'answer_aliases':['Paris']}
    pool=[{'dataset':'two_wiki','question_id':'x','context':'Bad\nParis','context_hash':text_hash('Bad\nParis'),'context_id':'x'}]
    try:m.sample_negatives(q,pool,1,42,Length(),max_draws=5);raise AssertionError('invalid negative accepted')
    except ValueError:pass
