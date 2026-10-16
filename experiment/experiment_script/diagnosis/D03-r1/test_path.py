import unittest
from path_order import validate_plan,local_order,verifier_accepts,CHECKS
class Tests(unittest.TestCase):
    def setUp(self):
        self.keys=['c','x','a'];self.texts={'a':'Arin, also known as The Swift, plays for Club B.','c':'City C hosts Club B.','x':'Unrelated.'}
        self.p={'abstain':False,'anchor':'The Swift','goal_phrase':'Which city','answer_type':'city','binding':{'passage_id':'a','entity':'Arin','quotes':[self.texts['a']]},'edges':[
          {'passage_id':'a','subject':'Arin','relation':'plays for','object':'Club B','traverse':'forward','quotes':[self.texts['a']]},
          {'passage_id':'c','subject':'City C','relation':'hosts','object':'Club B','traverse':'reverse','quotes':[self.texts['c']]}]}
        self.q='Which city hosts the club of The Swift?'
    def test_reverse_and_alias(self):self.assertEqual(validate_plan(self.p,self.q,self.keys,self.texts),(['a','c'],'structurally_valid'))
    def test_local_swap(self):self.assertEqual(local_order(self.keys,['a','c']),['a','x','c'])
    def test_wrong_direction(self):
        self.p['edges'][1]['traverse']='forward';self.assertEqual(validate_plan(self.p,self.q,self.keys,self.texts)[1],'broken_entity_binding')
    def test_invented_binding(self):
        self.p['binding']['entity']='Invented';self.assertEqual(validate_plan(self.p,self.q,self.keys,self.texts)[1],'binding_entity_not_supported')
    def test_quote_rejected(self):
        self.p['binding']['quotes']=['invented'];self.assertFalse(validate_plan(self.p,self.q,self.keys,self.texts)[0])
    def test_abstain(self):
        self.p['abstain']=True;self.assertEqual(validate_plan(self.p,self.q,self.keys,self.texts)[1],'proposal_abstain')
    def test_verifier(self):
        v={'accept':True,'checks':{k:True for k in CHECKS}};self.assertTrue(verifier_accepts(v));v['checks']['anchor_identity']=False;self.assertFalse(verifier_accepts(v))
if __name__=='__main__':unittest.main()
