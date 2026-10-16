"""No model calls: factorial switches and Dense-protection invariants."""
import unittest
from run_dataset import CONDITIONS,bits,initial_for
from hipporag.qa_rescue import Passage
class Tests(unittest.TestCase):
 def test_eight_unique_conditions(self):
  self.assertEqual(len(set(CONDITIONS)),8);self.assertEqual({bits(c) for c in CONDITIONS},{(a,b,c) for a in (False,True) for b in (False,True) for c in (False,True)})
 def test_initial_branch_counts_all_groups(self):
  native=[Passage(str(i),str(i)) for i in range(20)];dense=[Passage('d'+str(i),'dense'+str(i)) for i in range(5)]
  for condition in CONDITIONS:
   dcd,sef,_=bits(condition);scored=[]
   result,trace=initial_for(native,dense,dcd,sef,lambda p:scored.append(p.id) or 0.)
   self.assertEqual(len(result),(10 if dcd else 5) if sef else 20)
   self.assertEqual(len(scored),(10 if dcd else 15) if sef else 0)
   self.assertFalse(set(scored)&{p.id for p in dense})
 def test_overlap_dense_identity_wins(self):
  native=[Passage(str(i),str(i)) for i in range(20)];dense=[Passage(str(i),str(i)) for i in range(10,15)]
  scored=[];result,_=initial_for(native,dense,True,True,lambda p:scored.append(p.id) or 0.)
  self.assertEqual(scored,[str(i) for i in range(5,10)]);self.assertTrue({str(i) for i in range(10,15)}<={p.id for p in result})
if __name__=='__main__':unittest.main()
