import json,unittest
from unittest.mock import Mock,patch
from hipporag.qa_rescue import SequentialRescue,Passage,ProtocolError
from hipporag.question_planner import QuestionPlanner

class Tests(unittest.TestCase):
    def test_planner_only_routes_plan(self):
        planner=Mock(return_value=(json.dumps({'subquestions':['q1','q2']}),{'finish_reason':'stop','prompt_tokens':1,'completion_tokens':1,'total_tokens':2}))
        qa=Mock(return_value=(json.dumps({'answerable':True,'answer':'A','evidence_ids':['a']}),{'finish_reason':'stop','prompt_tokens':1,'completion_tokens':1,'total_tokens':2}))
        result=SequentialRescue(qa,lambda *a:[],lambda m:10,planner=planner).run('original',[Passage('a','text')])
        self.assertEqual(planner.call_count,1);self.assertEqual(qa.call_count,3)
        self.assertEqual(json.loads(planner.call_args.args[0][-1]['content']),{'question':'original'})
        self.assertEqual(result['calls'][0]['component'],'plan')
    def test_transport_no_context_and_json_schema_prompt(self):
        client=QuestionPlanner('deepseek-ai/DeepSeek-V4.1-Flash','http://127.0.0.1:12345/v1')
        client.client.close();client.client=Mock()
        client.client.post.return_value.json.return_value={'choices':[{'message':{'content':'{"subquestions":["q1","q2"]}'},'finish_reason':'stop'}],'usage':{'prompt_tokens':1,'completion_tokens':2,'total_tokens':3}}
        messages=[{'role':'system','content':'Compile question.'},{'role':'user','content':'{"question":"q"}'}]
        raw,meta=client(messages,{'type':'object','properties':{'subquestions':{'type':'array'}}},1000)
        req=client.client.post.call_args.kwargs['json'];self.assertEqual(req['model'],'deepseek-ai/DeepSeek-V4.1-Flash');self.assertFalse(req['enable_thinking']);self.assertIn('subquestions',req['messages'][0]['content'])
        self.assertEqual(messages[0]['content'],'Compile question.')
        with self.assertRaises(ProtocolError):client([{'role':'user','content':'{"question":"q","context":"leak"}'}],{},100)
    def test_credentials_not_in_url(self):
        with self.assertRaises(ValueError):QuestionPlanner('x','https://secret:secret@example.com/v1')
if __name__=='__main__':unittest.main()
