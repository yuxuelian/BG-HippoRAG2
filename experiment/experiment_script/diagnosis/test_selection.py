"""No network/model tests for diagnostic selection invariants."""
import unittest
from run_diagnosis import interleave,linked_order,prompt,GEN

class SelectionTests(unittest.TestCase):
    def test_interleave_preserves_exact_set(self):
        keys=['a','b','c','d'];result=interleave(keys,['a','b','c'],['b','d','a'])
        self.assertEqual(result,['a','b','d','c'])
        self.assertEqual(set(result),set(keys));self.assertEqual(len(result),len(keys))
    def test_links_deterministic_and_set_preserving(self):
        texts={'a':'Alice\nAlice lives in Paris','b':'Paris\nFrance capital','c':'Other\nNothing'}
        keys=list(texts);self.assertEqual(linked_order('Where does Alice live?',keys,texts),keys)
    def test_generation_flags(self):
        p=prompt('q',['a'],{'a':'Title\nBody'})
        self.assertFalse(p['enable_thinking']);self.assertFalse(p['chat_template_kwargs']['enable_thinking'])
        self.assertEqual(p['max_tokens'],2000)
        self.assertEqual(p['messages'][-1]['content'],'Wikipedia Title: Title\nBody\n\nQuestion: q\nAnswer: ')

if __name__=='__main__':unittest.main()
