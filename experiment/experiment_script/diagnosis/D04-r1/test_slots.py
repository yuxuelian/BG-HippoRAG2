import unittest
from slot_order import validate_slots,validate_binding,make_units,local_order
class Tests(unittest.TestCase):
    def setUp(self):
        self.keys=['b','x','a'];self.texts={'a':'Arin plays for Club B.','b':'City C hosts Club B.','x':'Other.'}
        self.plan={'abstain':False,'answer_slot':'s1','slots':[{'id':'s1','query':'Find club of Arin','depends_on':[],'value_type':'club'},{'id':'s2','query':'Find city hosting {s1}','depends_on':['s1'],'value_type':'city'}]}
    def test_answer_not_last(self):self.assertEqual(validate_slots(self.plan),'valid_plan')
    def test_dependency(self):
        self.plan['slots'][0]['depends_on']=['s2'];self.assertEqual(validate_slots(self.plan),'forward_or_missing_dependency')
    def test_support_ids(self):
        u=make_units(self.keys,self.texts);self.assertEqual(validate_binding({'abstain':False,'value':'Club B','unit_ids':['P2S0']},u),(['a'],'bound'))
    def test_fake_id(self):self.assertEqual(validate_binding({'abstain':False,'value':'Club B','unit_ids':['fake']},make_units(self.keys,self.texts))[1],'unknown_unit')
    def test_ungrounded_value(self):self.assertEqual(validate_binding({'abstain':False,'value':'Invented','unit_ids':['P2S0']},make_units(self.keys,self.texts))[1],'value_not_grounded')
    def test_local_positions(self):self.assertEqual(local_order(self.keys,['a','b']),['a','x','b'])
    def test_units_literal(self):
        for u in make_units(self.keys,self.texts).values():self.assertIn(u['text'],self.texts[u['passage_id']])
if __name__=='__main__':unittest.main()
