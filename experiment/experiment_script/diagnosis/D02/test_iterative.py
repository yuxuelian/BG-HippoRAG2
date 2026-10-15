import unittest
from iterative_order import validate_facts,frontier,fuse,iterative_order

class Tests(unittest.TestCase):
    def setUp(self):
        self.keys=['a','b','c'];self.texts={'a':'Film A\nFilm A was directed by Jane Smith.','b':'Jane Smith\nJane Smith died in Paris.','c':'Paris\nParis is in France.'}
        self.facts=[{'passage_id':'a','subject':'Film A','relation':'was directed by','object':'Jane Smith','quote':'Film A was directed by Jane Smith.'},{'passage_id':'b','subject':'Jane Smith','relation':'died in','object':'Paris','quote':'Jane Smith died in Paris.'}]
    def test_grounding_rejects_invention(self):
        valid,rejected=validate_facts({'facts':self.facts+[dict(self.facts[0],object='Invented')]},self.keys,self.texts)
        self.assertEqual(len(valid),2);self.assertEqual(len(rejected),1)
    def test_no_future_evidence_used(self):
        entities,_=frontier('Where?', ['a'],['b','c'],self.facts,self.texts)
        self.assertEqual(entities,['Jane Smith']);self.assertNotIn('Paris',entities)
    def test_updates_bridge_after_selection(self):
        queries=[]
        def rank(q,keys,step):queries.append(q);return list(keys)
        order,trace=iterative_order('Where did the director die?',self.keys,self.texts,self.facts,rank)
        self.assertEqual(set(order),set(self.keys));self.assertEqual(trace[1]['frontier_entities'],['Jane Smith'])
        self.assertIn('Jane Smith',queries[1])
    def test_complete_permutation_required(self):
        with self.assertRaises(ValueError):fuse(self.keys,['a'],self.keys)
    def test_no_facts_static_order(self):
        order,trace=iterative_order('q',self.keys,self.texts,[],lambda q,k,s:list(reversed(k)))
        self.assertEqual(order,['c','b','a']);self.assertFalse(any(t.get('activated') for t in trace))

if __name__=='__main__':unittest.main()
