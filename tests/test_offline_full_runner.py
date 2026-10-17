import ast
from pathlib import Path
import tempfile
import json
import unittest

SOURCE=Path('experiment/experiment_script/ablation/ABL02-dsrr-only/offline_full_dataset.py')
class Tests(unittest.TestCase):
 def test_runner_cannot_call_planner_and_only_projects_array(self):
  text=SOURCE.read_text();tree=ast.parse(text)
  self.assertNotIn('QuestionPlanner',text);self.assertNotIn('DS_API_KEY',text);self.assertNotIn('def plan(',text)
  self.assertIn('answer_offline(DSRR(',text)
  from hipporag.offline_decomposition import validate_decomposition
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);p=root/'decomposed-questions/items/hotpotqa/x.json';p.parent.mkdir(parents=True)
   p.write_text(json.dumps({'id':'x','question':'Original','answers':['secret'],'decomposed_questions':['q1']}))
   namespace={'OWNER':root,'load':lambda p:json.loads(p.read_text()),'validate_decomposition':validate_decomposition,'ProtocolError':ValueError,'time':__import__('time')}
   node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='wait_for_decomposition')
   exec(compile(ast.Module(body=[node],type_ignores=[]),'wait','exec'),namespace)
   row=namespace['wait_for_decomposition']('hotpotqa','x','Original')
   self.assertEqual(set(row),{'id','question','decomposed_questions'})
   with self.assertRaisesRegex(ValueError,'identity'):namespace['wait_for_decomposition']('hotpotqa','x','Other')
if __name__=='__main__':unittest.main()
