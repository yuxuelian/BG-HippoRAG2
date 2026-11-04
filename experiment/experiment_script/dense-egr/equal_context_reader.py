#!/usr/bin/env python3
"""Equal-context, equal-reader main comparison.

Runtime reads frozen retrieval traces only and never reads Gold. For every
question, HippoRAG2(Match) fixes K_q unique passage slots. Each method's
ordered evidence is deduplicated and truncated to at most K_q, then the same
Qwen reader prompt and decoding configuration produce a fresh answer.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pyarrow.parquet as pq
from openai import OpenAI

ROOT=Path(__file__).resolve().parents[3]
EXP=ROOT/'experiment'
SHARED=EXP/'shared'
SEALED=EXP/'sealed/full1000-three-datasets-v1'
BASE=ROOT.parent/'baseline'
PROP=BASE/'PropRAG/experiment/experiment_results/bg-index-6ad7993/full-approved'
SDRAG=BASE/'SDRAG/experiment/experiment_results/sdraq-bg-qwen-bge-v6'
S2G=BASE/'S2G-RAG/experiment/experiment_results/S2G-Qwen-Judge/directfull-20261030T102946Z'
S2G_CORPUS=BASE/'S2G-RAG/experiment/shared/01_corpora'
OUTPUT=EXP/'experiment_results/dense-egr/equal-context-reader-v1'
DATASETS={'hotpotqa':'hotpotqa','two_wiki':'2wiki','musique':'musique'}
METHODS=('HippoRAG2-Match','PropRAG','SDRAG','S2G-RAG','BG-HippoRAG2')
MODEL='Qwen3.5-9B-AWQ-4bit'
ENDPOINT='http://127.0.0.1:9999/v1'
PROMPT='''Answer the question using only the retrieved evidence below. If the evidence is insufficient, answer Unknown. Return only a short final answer without explanation.
Evidence:
{evidence}
Question: {question}
Answer:'''
PROMPT_HASH=hashlib.sha256(PROMPT.encode()).hexdigest()

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def atomic(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');os.replace(tmp,path)
def rows(path):return [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()]
def item_dir(root):return Path(root)/'items'
def load_source(path):
 data={}
 for f in Path(path).glob('*.json'):
  x=json.loads(f.read_text());qid=x.get('id',x.get('query_id'));assert qid is not None and qid not in data;data[qid]=x
 assert len(data)==1000
 return data
def key(qid):return hashlib.sha256(qid.encode()).hexdigest()
def cid_text(title,text):return 'chunk-'+hashlib.md5((title+'\n'+text).encode()).hexdigest()
def clean_answer(text):
 text=text.strip()
 if 'Answer:' in text:text=text.rsplit('Answer:',1)[1].strip()
 text=text.splitlines()[0].strip() if text else ''
 text=re.sub(r'^\*\*(.*?)\*\*$',r'\1',text).strip().strip('"\'`').strip()
 return text

class Reader:
 def __init__(self):self.client=OpenAI(base_url=ENDPOINT,api_key='EMPTY',timeout=6000,max_retries=0)
 def ask(self,question,texts):
  evidence='\n\n'.join(f'[{i}] {text}' for i,text in enumerate(texts,1)) if texts else '(no evidence)'
  prompt=PROMPT.format(evidence=evidence,question=question)
  for budget in (256,512):
   response=self.client.chat.completions.create(model=MODEL,messages=[{'role':'user','content':prompt}],temperature=0,max_tokens=budget,extra_body={'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}})
   text=response.choices[0].message.content or '';u=response.usage;finish=response.choices[0].finish_reason
   if finish=='stop' and text.strip():return clean_answer(text),{'prompt_tokens':u.prompt_tokens,'completion_tokens':u.completion_tokens,'total_tokens':u.total_tokens,'finish_reason':finish,'budget':budget}
  raise RuntimeError('reader did not return a non-empty complete answer')

def evidence_ids(method,item):
 if method=='HippoRAG2-Match':return list(item['initial_context_ids'])
 if method=='BG-HippoRAG2':return list(item['context_ids'])
 if method=='PropRAG':return list(item['retrieved_passage_keys'])
 if method=='SDRAG':return list(item['context_ids'])
 if method=='S2G-RAG':
  out=[]
  for turn in item['turns']:
   for selected in turn.get('selected_sentences',[]):
    if selected.get('sentence_ids'):out.append(selected['passage_id'])
  return out
 raise ValueError(method)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dataset',required=True,choices=list(DATASETS));ap.add_argument('--limit',type=int,default=1000);ap.add_argument('--workers',type=int,default=10);ap.add_argument('--stage',default='full');a=ap.parse_args();ds=a.dataset;dsn=DATASETS[ds]
 questions=rows(SHARED/'00_1000_query'/f'{ds}.jsonl')[:a.limit];assert len(questions)==a.limit and len({x['id'] for x in questions})==a.limit
 # Dataset-local passage text identity. No question/Gold fields are used.
 root=SHARED/'02_indexs'/ds;seal=json.loads((root/'SEALED.json').read_text());work=root/Path(seal['native_index_manifest']).parent
 table=pq.read_table(work/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content']).to_pylist();bgtext={x['hash_id']:x['content'] for x in table}
 s2g_corpus={x['id']:x for x in rows(S2G_CORPUS/dsn/'passages.jsonl')}
 sources={
  'HippoRAG2-Match':load_source(SEALED/ds/'runs/native-matched/full/items'),
  'BG-HippoRAG2':load_source(SEALED/ds/'runs/dense-egr/full/items'),
  'PropRAG':load_source(PROP/ds/'items'),
  'SDRAG':load_source(SDRAG/ds/'full/items'),
  'S2G-RAG':load_source(S2G/dsn/'full/items')}
 assert all({q['id'] for q in questions} <= set(x) for x in sources.values())
 def canonical(method,i):
  if method in ('HippoRAG2-Match','BG-HippoRAG2','SDRAG'):
   if i not in bgtext:raise ValueError(f'missing BG passage {i}')
   return i,bgtext[i]
  if method=='PropRAG':
   if not i.startswith('chunk-'):raise ValueError('bad PropRAG id')
   text=i[6:];return 'chunk-'+hashlib.md5(text.encode()).hexdigest(),text
  if method=='S2G-RAG':
   p=s2g_corpus[i];return cid_text(p['title'],p['text']),p['title']+'\n'+p['text']
  raise ValueError(method)
 output=OUTPUT/a.stage/ds;output.mkdir(parents=True,exist_ok=False)
 manifest={'schema':'equal-context-reader-v1','dataset':ds,'methods':list(METHODS),'count':a.limit,'workers':a.workers,'model':MODEL,'endpoint':ENDPOINT,'prompt':PROMPT,'prompt_sha256':PROMPT_HASH,'index_seal_sha256':sha(root/'SEALED.json'),'budget':'K_q = unique HippoRAG2(Match) evidence count; per-method ordered dedupe truncated to at most K_q','reader':'same prompt/decoding for every method','gold_access':'none_at_runtime','status':'running'}
 atomic(output/'run-manifest.json',manifest)
 reader=Reader();lock=threading.Lock()
 def one(job):
  method,q=job;item=sources[method][q['id']];k=len(dict.fromkeys(evidence_ids('HippoRAG2-Match',sources['HippoRAG2-Match'][q['id']])))
  ordered=[]
  for x in evidence_ids(method,item):
   if x in ordered:continue
   ordered.append(x)
   if len(ordered)>=k:break
  canonical_ids=[];texts=[]
  for x in ordered:
   cid,text=canonical(method,x);canonical_ids.append(cid);texts.append(text)
  answer,usage=reader.ask(q['question'],texts)
  record={'status':'success','id':q['id'],'question':q['question'],'method':method,'matched_k':k,'actual_contexts':len(texts),'evidence_ids':canonical_ids,'answer':answer,'usage':usage,'gold_exposed_to_models':False}
  atomic(output/method/'items'/(key(q['id'])+'.json'),record)
 def work(method):
  with ThreadPoolExecutor(max_workers=a.workers) as pool:
   for _ in pool.map(lambda q:one((method,q)),questions):pass
  found=list((output/method/'items').glob('*.json'));assert len(found)==a.limit and len({json.loads(f.read_text())['id'] for f in found})==a.limit
  atomic(output/method/'closed.json',{'status':'closed','requested':a.limit,'completed':len(found),'gold_access':'none_at_runtime'})
 try:
  for method in METHODS:work(method)
  manifest.update(status='complete',completed={m:len(list((output/m/'items').glob('*.json'))) for m in METHODS})
  atomic(output/'run-manifest.json',manifest)
 except BaseException as e:
  manifest.update(status='failed',error=repr(e));atomic(output/'run-manifest.json',manifest);raise

if __name__=='__main__':main()
