import json,unittest
from hipporag.dsrr import DSRR,Passage,RescueSettings

def ans(value=None,ids=None,failure='evidence_missing'):
    return {'answerable':value is not None,'answer':value,'evidence_ids':ids or [],'failure_type':'none' if value is not None else failure,'missing_relation':'' if value is not None else 'birthplace'}
class Model:
    def __init__(self,outputs):self.outputs=list(outputs);self.requests=[]
    def __call__(self,m,s,b):
        if 'subquestions' in s['properties']:
            from hipporag.decomposition_prompt import decomposition_question
            self.requests.append({'question':decomposition_question(m)})
        else:self.requests.append(json.loads(m[1]['content']))
        return json.dumps(self.outputs.pop(0)),{'finish_reason':'stop','prompt_tokens':10,'completion_tokens':1,'total_tokens':11}
class Tests(unittest.TestCase):
    def test_resolved_question_used_by_qa_and_route(self):
        model=Model([{'subquestions':['Find mentor','Where was that person born?']},ans('Arin',['a']),
            {'consistent':True,'resolved_question':'Where was Arin born?','bindings':[{'history_index':0,'value':'Arin'}]},
            ans(),{'action':'search','query_seed':'Arin birthplace','evidence_ids':[]},ans('Paris',['b']),ans('Paris',['b'])])
        out=DSRR(model,lambda *a:[Passage('b','Arin born Paris')],lambda m:10).run('Original',[Passage('a','mentor Arin')])
        self.assertEqual(out['answer'],'Paris');self.assertTrue(out['completed_sequential'])
        for data in model.requests[3:6]:self.assertEqual(data['current_question'],'Where was Arin born?')
    def test_unfounded_resolution_not_adopted(self):
        model=Model([{'subquestions':['q1','q2']},ans('Arin',['a']),{'consistent':True,'resolved_question':'Other question','bindings':[{'history_index':0,'value':'Invented'}]},ans('B',['a']),ans('C',['a'])])
        out=DSRR(model,lambda *a:[],lambda m:10).run('Original',[Passage('a','text')]);self.assertEqual(out['history'][1]['question'],'q2')
    def test_recheck_once_no_search(self):
        model=Model([{'subquestions':['q1']},ans(failure='calculation_needed'),{'action':'recheck','query_seed':'','evidence_ids':['a']},ans('2',['a']),ans('2',['a'])])
        out=DSRR(model,lambda *a:self.fail('no search'),lambda m:10).run('Original',[Passage('a','1+1')]);self.assertTrue(out['completed_sequential']);self.assertEqual(out['rescue_rounds'],0)
    def test_feedback_next_route(self):
        model=Model([{'subquestions':['q1']},ans(),{'action':'search','query_seed':'seed one','evidence_ids':[]},ans(),
            {'action':'search','query_seed':'seed two','evidence_ids':[]},ans('A',['b']),ans('A',['b'])])
        out=DSRR(model,lambda *a:[Passage('b','Title\nText')],lambda m:10).run('Original',[Passage('a','Old')])
        self.assertEqual(model.requests[4]['retrieval_feedback'][0]['new_ids'],['b']);self.assertEqual(out['rescue_rounds'],2)
    def test_contradictory_abstention_discards_text(self):
        bad={'answerable':False,'answer':'no','evidence_ids':['a'],'failure_type':'conflicting_evidence','missing_relation':'identity'}
        model=Model([{'subquestions':['q1']},bad,{'action':'stop','query_seed':'','evidence_ids':[]},ans('A',['a'])])
        out=DSRR(model,lambda *a:self.fail(),lambda m:10).run('Original',[Passage('a','text')])
        self.assertTrue(out['fallback']);self.assertEqual(out['history'],[]);self.assertEqual(out['answer'],'A')
        self.assertTrue(any(e['kind']=='contradictory_abstention' and e['discarded_answer']=='no' for e in out['events']))
        self.assertTrue(any(e['kind']=='response' and '"no"' in e['raw'] for e in out['events']))

    def test_verbose_value_goes_to_bounded_fallback(self):
        model=Model([{'subquestions':['q1']},ans('word '*41,['a']),ans('A',['a'])])
        out=DSRR(model,lambda *a:self.fail('format is not missing evidence'),lambda m:10).run('Original',[Passage('a','text')])
        self.assertEqual(out['answer'],'A');self.assertEqual(out['history'],[]);self.assertTrue(out['fallback'])
        self.assertEqual(out['failure_reason'],'answer_format_invalid')
        self.assertTrue(any(e['kind']=='answer_format_rejected' for e in out['events']))
    def test_verbose_fallback_is_unknown_not_truncated(self):
        model=Model([{'subquestions':['q1']},ans('word '*41,['a']),ans('word '*42,['a'])])
        out=DSRR(model,lambda *a:self.fail(),lambda m:10).run('Original',[Passage('a','text')])
        self.assertEqual(out['answer'],'Unknown');self.assertEqual(out['history'],[])
    def test_duplicate_valid_citations_normalized(self):
        model=Model([{'subquestions':['q1']},ans('A',['a','a']),ans('A',['a'])])
        out=DSRR(model,lambda *a:self.fail(),lambda m:10).run('Original',[Passage('a','text')])
        self.assertEqual(out['history'][0]['evidence_ids'],['a'])
        self.assertTrue(any(e['kind']=='citation_ids_normalized' for e in out['events']))
    def test_feedback_label_bounded_in_schema_and_runtime(self):
        bad=ans();bad['missing_relation']='repeated explanation '*10
        model=Model([{'subquestions':['q1']},bad,ans('A',['a'])])
        schemas=[]
        def llm(messages,schema,budget):
            schemas.append(schema);return model(messages,schema,budget)
        out=DSRR(llm,lambda *a:self.fail(),lambda m:10,RescueSettings(answer_tokens=2000)).run('Original',[Passage('a','text')])
        self.assertEqual(schemas[1]['properties']['missing_relation']['maxLength'],96)
        self.assertEqual(out['answer'],'A');self.assertEqual(out['history'],[])
        self.assertEqual(out['failure_reason'],'failure_feedback_too_long')
    def test_truncated_answer_remains_protocol_failure(self):
        from hipporag.dsrr import ProtocolError
        model=Model([{'subquestions':['q1']}])
        def llm(messages,schema,budget):
            if 'subquestions' in schema['properties']:return model(messages,schema,budget)
            return '{"answerable":false',{'finish_reason':'length','prompt_tokens':10,'completion_tokens':budget,'total_tokens':10+budget}
        with self.assertRaisesRegex(ProtocolError,'did not finish normally'):
            DSRR(llm,lambda *a:self.fail(),lambda m:10).run('Original',[Passage('a','text')])
    def test_offline_array_bypasses_decomposition_even_with_planner(self):
        model=Model([ans('A',['a']),ans('A',['a'])])
        def forbidden(*args):self.fail('Offline mode must not invoke DeepSeek')
        out=DSRR(model,lambda *a:self.fail(),lambda m:10,planner=forbidden).run('Original',[Passage('a','text')],decomposed_questions=['q1'])
        self.assertEqual(out['answer'],'A')
        self.assertFalse(any(c['component']=='plan' for c in out['calls']))
        self.assertTrue(any(e['kind']=='offline_decomposition' for e in out['events']))
    def test_stop_uses_live_fallback(self):
        model=Model([{'subquestions':['q1']},ans(),{'action':'stop','query_seed':'','evidence_ids':[]},ans('A',['a'])])
        out=DSRR(model,lambda *a:self.fail(),lambda m:10).run('Original',[Passage('a','text')]);self.assertTrue(out['fallback']);self.assertEqual(out['answer'],'A')
if __name__=='__main__':unittest.main()
