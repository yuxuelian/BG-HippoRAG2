"""Replay recorded 900 query executions; assert actual messages and final answers.
No API, no Gold, no judging, no regeneration. Any cache miss is a hard failure.
"""
import sys,json,hashlib
from pathlib import Path
ROOT=Path('/home/kaibo/DCF-RAG/jcr-dense-only');OLD=Path('/home/kaibo/DCF-RAG/DCF-RAG');sys.path.insert(0,str(ROOT/'src'))
from hipporag.egr_chain import EvidenceChainRepairRunner
from hipporag.egr_verifier import verify_answer
from hipporag.egr_gate import decide
from hipporag.evidence import Passage
import pyarrow.parquet as pq

def load(p):return json.loads(p.read_text())
def main():
 table=pq.read_table(OLD/'experiment/shared/02_indexs/hotpotqa/gemma-4-E4B-it-AWQ-INT4_bge-m3/chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content']);texts=dict(zip(table['hash_id'].to_pylist(),table['content'].to_pylist()))
 report={'checked':0,'routed':0,'bypass':0,'messages_matched':0,'answers_equal':0,'contexts_equal':0};details=[]
 dirs=[ROOT/'experiment/experiment_results/jcr-grounded-gate-live400-v1/run-101-500',ROOT/'experiment/experiment_results/jcr-grounded-gate-live500-v1/run-501-1000']
 for directory in dirs:
  for path in sorted((directory/'JOINT/items').glob('*.json')):
   x=load(path);baseline=load(Path(x['source_baseline']));initial=[Passage(k,texts[k]) for k in x['initial_context_ids']];decision=decide(x['question'],baseline['answer'],[p.text for p in initial]);assert decision.route_to_repair==x['gate']['route_to_jcr'],path.name
   report['checked']+=1
   if not decision.route_to_repair:
    assert baseline['answer']==x['answer'];report['bypass']+=1;report['answers_equal']+=1;report['contexts_equal']+=1;continue
   report['routed']+=1;calls=x['calls'];cursor=0;events=[]
   plans=load(OLD/f'experiment/experiment_results/ablation/ABL02-dsrr-only/decomposed-questions/items/hotpotqa/{x["query_id"]}.json')['decomposed_questions']
   retrievals=[e for e in x['events'] if e.get('kind')=='retrieval'];ret_cursor=0
   def judge(messages):
    nonlocal cursor
    saved=load(Path(calls[cursor]['request']));assert saved['payload']['messages']==messages, (x['query_id'],cursor,'prompt drift')
    cursor+=1;choice=saved['response']['choices'][0]
    return ('TRUNCATED_OUTPUT' if choice['finish_reason']!='stop' else choice['message']['content']),saved['response']['usage']
   def retrieve(seed,k,round_number,existing):
    nonlocal ret_cursor
    e=retrievals[ret_cursor];ret_cursor+=1;assert e['attempt']['seed']==seed and k==3
    return [Passage(id,texts[id]) for id in e['attempt']['new_context_ids']]
   result=EvidenceChainRepairRunner(judge,retrieve,events.append).run(x['question'],plans,initial)
   result=verify_answer(x['question'],plans,result,judge,events)
   assert cursor==len(calls) and ret_cursor==len(retrievals)
   assert result['answer']==x['answer'],(x['query_id'],'answer drift')
   assert [p.id for p in result['context']]==x['context_ids']
   report['messages_matched']+=cursor;report['answers_equal']+=1;report['contexts_equal']+=1;details.append({'id':x['query_id'],'matched_calls':cursor})
 assert report['checked']==900
 out=ROOT/'experiment/experiment_results/egr-refactor-validation';out.mkdir(exist_ok=True);(out/'replay-audit.json').write_text(json.dumps({'report':report,'routed_details':details},indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
