"""Model-free new pipeline invariants, bounded rescue and adapter integration."""
import json
from types import SimpleNamespace
import unittest
import tempfile
from unittest.mock import patch
from hipporag.qa_rescue import Passage, select_initial, merge_passages, SequentialRescue, RescueSettings, ProtocolError
from hipporag.qa_rescue_adapter import HippoRescueAdapter
from hipporag.utils.config_utils import BaseConfig
from hipporag.utils.misc_utils import compute_mdhash_id


def answer(value=None, ids=None):
    return {'answerable': value is not None, 'answer': value, 'evidence_ids': ids or []}


class FakeLLM:
    def __init__(self, outputs): self.outputs = list(outputs); self.requests = []
    def __call__(self, messages, schema, budget):
        self.requests.append(json.loads(messages[1]['content']))
        if not self.outputs: raise AssertionError('Unexpected call')
        return json.dumps(self.outputs.pop(0)), {'finish_reason': 'stop', 'prompt_tokens': 10, 'completion_tokens': 2, 'total_tokens': 12}


class RescueTests(unittest.TestCase):
    def test_duplicate_citations_are_sets(self):
        qa=FakeLLM([answer('A',['a','a']),answer('A',['a'])])
        out=SequentialRescue(qa,lambda *a:self.fail(),lambda m:10).run('Original',[Passage('a','text')],decomposed_questions=['q1'])
        self.assertEqual(out['history'][0]['evidence_ids'],['a'])
    def test_abstention_text_discarded(self):
        qa=FakeLLM([{'answerable':False,'answer':'No','evidence_ids':['a']},{'query_seed':'new fact'},answer('A',['a']),answer('A',['a'])])
        out=SequentialRescue(qa,lambda *a:[],lambda m:10).run('Original',[Passage('a','text')],decomposed_questions=['q1'])
        self.assertEqual(out['answer'],'A')
        self.assertTrue(any(e['kind']=='contradictory_abstention' for e in out['events']))
    def test_long_answer_fallback_without_truncation(self):
        qa=FakeLLM([answer('word '*41,['a']),answer('A',['a'])])
        out=SequentialRescue(qa,lambda *a:self.fail(),lambda m:10).run('Original',[Passage('a','text')],decomposed_questions=['q1'])
        self.assertEqual(out['answer'],'A');self.assertEqual(out['history'],[])
        self.assertEqual(out['failure_reason'],'answer_format_invalid')
    def test_offline_array_does_not_call_planner(self):
        qa=FakeLLM([answer('A',['a']),answer('A',['a'])])
        def forbidden(*args):self.fail('offline old engine must not decompose')
        out=SequentialRescue(qa,forbidden,lambda m:10,planner=forbidden).run('Original',[Passage('a','text')],decomposed_questions=['q1'])
        self.assertEqual(out['answer'],'A')
        self.assertEqual(len(out['calls']),2)
        self.assertFalse(any(c['component']=='plan' for c in out['calls']))

    def test_dense_tail_and_overlap_never_scored(self):
        native = [Passage(str(i), str(i)) for i in range(15)]
        dense = [Passage(str(i), str(i)) for i in (7, 8, 9, 10, 11, 12, 13, 14, 15, 16)]
        scored = []
        result, trace = select_initial(native, dense, 5, lambda p: scored.append(p.id) or 0.)
        self.assertEqual(scored, ['5','6'])
        self.assertEqual(set(p.id for p in result), {str(i) for i in range(5)} | {p.id for p in dense})
        self.assertFalse(trace['dense_filter_enabled'])

    def test_max40_no_hidden_truncation(self):
        r, _ = select_initial([Passage(str(i),str(i)) for i in range(30)], [Passage(str(i),str(i)) for i in range(30,40)],5)
        self.assertEqual(len(r),40)

    def test_merge_identity_provenance(self):
        r = merge_passages([Passage('a','text',[{'branch':'native'}])],[Passage('a','text',[{'branch':'dense'}])])
        self.assertEqual(len(r),1); self.assertEqual(len(r[0].sources),2)
        with self.assertRaises(ProtocolError): merge_passages(r,[Passage('a','other')])

    def test_rescue_same_step_history_all_context(self):
        model=FakeLLM([{'subquestions':['Who?','Where?']},answer(),{'query_seed':'Arin mentor'},answer('Arin',['a']),answer('Paris',['b']),answer('Paris',['b'])])
        retrieved=[]
        def retrieve(q,r): retrieved.append((q,r)); return [Passage('b','extra')]
        out=SequentialRescue(model,retrieve,lambda m:100).run('Original?',[Passage('a','original')])
        self.assertTrue(out['completed_sequential']);self.assertEqual(retrieved,[('Arin mentor',1)])
        self.assertEqual([p.id for p in out['context']],['a','b'])
        # Retried Who has no failed answers in history; Where receives Who/Arin.
        self.assertEqual(model.requests[3]['current_question'],'Who?')
        self.assertEqual(model.requests[3]['completed_qa'],[])
        self.assertEqual(model.requests[4]['completed_qa'][0]['answer'],'Arin')
        self.assertEqual(len(model.requests[4]['context_all']),2)
        self.assertEqual(out['history'][-1]['question'],'Original?')

    def test_final_original_question_can_rescue(self):
        model=FakeLLM([{'subquestions':['q1','q2']},answer('x',['a']),answer('y',['a']),answer(),{'query_seed':'final missing attribute'},answer('final',['b'])])
        out=SequentialRescue(model,lambda s,r:[Passage('b','new')],lambda m:10).run('original',[Passage('a','old')])
        self.assertEqual(out['answer'],'final');self.assertEqual(out['rescue_rounds'],1)
        self.assertEqual(model.requests[-1]['current_question'],'original')
        self.assertEqual(len(model.requests[-1]['completed_qa']),2)

    def test_strict_reranker_rejects_short_and_duplicates(self):
        from hipporag.passage_rerank import PassageReranker
        class Fake:
            def infer(self,m):return '{"indices":[0,0,999]}',{},False
        with self.assertRaises(ValueError):PassageReranker(Fake()).rerank('q',['a','b'],2,strict=True)

    def test_single_subquestion_allowed(self):
        model=FakeLLM([{'subquestions':['One lookup?']},answer('A',['a']),answer('A',['a'])])
        out=SequentialRescue(model,lambda *a:self.fail('No retrieval expected'),lambda m:10).run('Original?',[Passage('a','t')])
        self.assertTrue(out['completed_sequential']);self.assertEqual(len(out['history']),2)

    def test_success_no_seed(self):
        model=FakeLLM([{'subquestions':['q1','q2']},answer('x',['a']),answer('y',['a']),answer('z',['a'])])
        out=SequentialRescue(model,lambda *args: self.fail('retrieval'),lambda m:10).run('q',[Passage('a','t')])
        self.assertEqual(out['rescue_rounds'],0); self.assertEqual(out['answer'],'z')

    def test_three_rounds_then_live_fallback(self):
        replies=[{'subquestions':['q1','q2']},answer()]
        for i in range(3): replies += [{'query_seed':f'missing entity {i}'},answer()]
        replies += [answer('fallback',['a'])]
        model=FakeLLM(replies);seen=[]
        out=SequentialRescue(model,lambda s,r:seen.append(r) or [],lambda m:10).run('q',[Passage('a','t')])
        self.assertEqual(seen,[1,2,3]);self.assertTrue(out['fallback']);self.assertEqual(out['answer'],'fallback');self.assertEqual(out['history'],[])
        self.assertEqual(model.requests[-1]['current_question'],'q')

    def test_duplicate_seed_stops(self):
        model=FakeLLM([{'subquestions':['q1','q2']},answer(),{'query_seed':'Arin place'},answer(),{'query_seed':'arin PLACE!'},answer()])
        seen=[];out=SequentialRescue(model,lambda s,r:seen.append(s) or [],lambda m:10).run('q',[Passage('a','t')])
        self.assertEqual(len(seen),1);self.assertEqual(out['failure_reason'],'duplicate_seed');self.assertEqual(out['answer'],'Unknown')

    def test_abstention_can_cite_insufficient_context(self):
        model=FakeLLM([{'subquestions':['q1','q2']},{'answerable':False,'answer':None,'evidence_ids':['a']},answer('fallback',['a'])])
        out=SequentialRescue(model,lambda *a:[],lambda m:10,RescueSettings(rounds_per_step=0)).run('q',[Passage('a','t')])
        self.assertTrue(out['fallback']);self.assertEqual(out['history'],[])

    def test_invalid_citation_is_protocol_not_rescue(self):
        model=FakeLLM([{'subquestions':['q1','q2']},answer('x',['bad'])])
        with self.assertRaises(ProtocolError):SequentialRescue(model,lambda *a:self.fail('no rescue'),lambda m:10).run('q',[Passage('a','t')])

    def test_budget_no_silent_truncation(self):
        model=FakeLLM([])
        out=SequentialRescue(model,lambda *a:[],lambda m:9000).run('q',[Passage('a','text')])
        self.assertEqual(out['answer'],'Unknown');self.assertEqual(out['failure_reason'],'context_budget_exhausted');self.assertEqual(model.requests,[])

    def test_rounds_zero(self):
        model=FakeLLM([{'subquestions':['q1','q2']},answer(),answer('fallback',['a'])])
        out=SequentialRescue(model,lambda *a:self.fail('disabled'),lambda m:10,RescueSettings(rounds_per_step=0)).run('q',[Passage('a','t')])
        self.assertEqual(out['rescue_rounds'],0);self.assertEqual(out['answer'],'fallback')

    def test_config_limits(self):
        for kwargs in ({'qa_top_k':31},{'qa_dense_top_k':11},{'rescue_rounds_per_step':-1}):
            with self.assertRaises(ValueError):BaseConfig(**kwargs)
        c=BaseConfig(qa_top_k=30,qa_dense_top_k=10)
        self.assertEqual(c.qa_dense_candidate_top_k,30)

    def test_query_store_resume_and_contract_check(self):
        from hipporag.qa_rescue_store import QueryStore
        with tempfile.TemporaryDirectory() as root:
            store=QueryStore(root,'q',{'model':'fake'})
            self.assertIsNone(store.completed())
            store.save({'answer':'A'})
            self.assertEqual(QueryStore(root,'q',{'model':'fake'}).completed()['answer'],'A')
            with self.assertRaises(ValueError):QueryStore(root,'q',{'model':'changed'})

    def test_total_round_budget_and_history(self):
        model=FakeLLM([{'subquestions':['q1','q2']},answer(),{'query_seed':'seed1'},answer('A',['a']),answer(),answer('fallback',['a'])])
        out=SequentialRescue(model,lambda s,r:[],lambda m:10,RescueSettings(rounds_per_question=1)).run('q',[Passage('a','t')])
        self.assertEqual(out['rescue_rounds'],1);self.assertEqual(len(out['history']),1)
        self.assertEqual(out['failure_reason'],'total_retrieval_budget')

    def test_core_qa_dispatch_has_final_ids_and_trace(self):
        from hipporag.HippoRAG import HippoRAG
        from hipporag.utils.misc_utils import QuerySolution
        rag=HippoRAG.__new__(HippoRAG)
        rag.global_config=SimpleNamespace(sequential_rescue_enabled=True,qa_workers=5)
        class Adapter:
            def __init__(self,r):pass
            def close(self):pass
            def run_persisted(self,s):return {'answer':'A','context':[Passage('a','text')],'history':[],'events':[]}
        with patch('hipporag.qa_rescue_adapter.HippoRescueAdapter',Adapter):
            qs,raw,meta=rag.qa([QuerySolution(question='q',docs=['original'])])
        self.assertEqual(qs[0].docs,['text']);self.assertEqual(qs[0].answer,'A')
        self.assertEqual(qs[0].to_dict()['final_passage_ids'],['a'])

    def test_adapter_end_to_end_with_fake_services(self):
        from hipporag.utils.misc_utils import QuerySolution
        config=BaseConfig(sequential_rescue_enabled=True,rescue_output_protocol='json',qa_dense_top_k=0,rescue_dense_top_k=0,
                          qa_tokenizer_url='http://127.0.0.1/tokenize',llm_base_url='http://127.0.0.1/v1',llm_name='fake')
        key=compute_mdhash_id('old',prefix='chunk-');newkey=compute_mdhash_id('new',prefix='chunk-')
        outputs=[{'subquestions':['q1','q2']},answer(),{'query_seed':'bridge seed'},answer('A',[newkey]),answer('B',[newkey]),answer('C',[newkey])]
        class LLM:
            def infer(self,messages,**kwargs):
                self.kwargs=kwargs
                return json.dumps(outputs.pop(0)),{'finish_reason':'stop','prompt_tokens':10,'completion_tokens':2,'total_tokens':12},False
        class Response:
            def raise_for_status(self):pass
            def json(self):return {'count':100,'data':[{'id':'fake'}]}
        class HTTP:
            def get(self,*a,**k):return Response()
            def post(self,*a,**k):return Response()
            def close(self):pass
        seeds=[]
        rag=SimpleNamespace(global_config=config,qa_llm=LLM(),retrieve=lambda qs,num_to_retrieve:seeds.extend(qs) or [QuerySolution(qs[0],['new'])])
        adapter=HippoRescueAdapter(rag);adapter.http.close();adapter.http=HTTP()
        try:out=adapter.run(QuerySolution('question',['old']))
        finally:adapter.close()
        self.assertEqual(out['answer'],'C');self.assertEqual(seeds,['bridge seed'])
        self.assertEqual([p.id for p in out['context']],[key,newkey])
        self.assertFalse(rag.qa_llm.kwargs['extra_body']['enable_thinking'])

    def test_adapter_dense_independent_and_no_sef_rescue(self):
        class Store:
            def get_row(self,k): return {'content':{'a':'A','b':'B','c':'C'}[k]}
        class Ranker:
            def rerank(self,q,texts,k,strict=False):
                self.args=(q,texts,k,strict);return [1]
        ranker=Ranker()
        rag=SimpleNamespace(global_config=BaseConfig(qa_top_k=1,qa_dense_top_k=1,rescue_native_top_k=1,rescue_dense_top_k=1),
            passage_node_keys=['a','b','c'], chunk_embedding_store=Store(),passage_reranker=ranker,
            retrieve=lambda qs,num_to_retrieve:[SimpleNamespace(docs=['C'])],dense_passage_retrieval=lambda q:([0,1,2],[1,.8,.3]))
        adapter=HippoRescueAdapter(rag)
        try:
            r=adapter.retrieve('seed',1)
            self.assertEqual([p.text for p in r],['C','B'])
            self.assertEqual(ranker.args,('seed',['A','B','C'],1,True))
        finally:adapter.close()

if __name__=='__main__':unittest.main()
