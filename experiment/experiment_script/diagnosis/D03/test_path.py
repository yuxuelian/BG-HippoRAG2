import unittest
from path_order import validate_plan,local_order,verifier_accepts,CHECKS

class Tests(unittest.TestCase):
    def setUp(self):
        self.keys=['b','x','a'];self.texts={'a':'Movie A was directed by Jane.','b':'Jane died in Paris.','x':'Other text'}
        self.plan={'abstain':False,'anchor':'Movie A','goal_phrase':'die','answer_type':'location','edges':[{'passage_id':'a','subject':'Movie A','relation':'directed by','object':'Jane','quotes':[self.texts['a']]},{'passage_id':'b','subject':'Jane','relation':'died in','object':'Paris','quotes':[self.texts['b']]}]}
    def test_local_positions(self):
        self.assertEqual(local_order(self.keys,['a','b']),['a','x','b'])
    def test_structure(self):
        self.assertEqual(validate_plan(self.plan,'Where did Movie A director die?',self.keys,self.texts),(['a','b'],'structurally_valid'))
    def test_broken_binding(self):
        self.plan['edges'][1]['subject']='Other'
        self.assertFalse(validate_plan(self.plan,'Where did Movie A director die?',self.keys,self.texts)[0])
    def test_abstain(self):
        self.plan['abstain']=True;self.assertEqual(validate_plan(self.plan,'q',self.keys,self.texts)[1],'proposal_abstain')
    def test_no_invented_quote(self):
        self.plan['edges'][0]['quotes']=['invented'];self.assertFalse(validate_plan(self.plan,'Where did Movie A director die?',self.keys,self.texts)[0])
    def test_all_verifier_checks(self):
        v={'accept':True,'checks':{k:True for k in CHECKS}};self.assertTrue(verifier_accepts(v));v['checks']['direction']=False;self.assertFalse(verifier_accepts(v))

if __name__=='__main__':unittest.main()
