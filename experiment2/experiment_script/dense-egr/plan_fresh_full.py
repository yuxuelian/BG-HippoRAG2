"""Gold-blind, bounded local planner for the authorized fresh full protocol."""
import argparse, concurrent.futures, hashlib, json
from pathlib import Path
from string import Template
from urllib.parse import urlparse
from common import atomic

PROMPT = Template('''Decompose the question into 1 to 4 short factual subquestions needed to answer it. Preserve named entities, relations and comparison direction. Do not answer the question. Do not guess intermediate entities: use explicit references to earlier steps. Return only numbered plain-text lines, no JSON, no commentary.
Example question: Where was the director of fictional film Z born?
1. Who directed fictional film Z?
2. Where was the director identified in step 1 born?
Question: $question''')

def parse(text):
 import re
 lines=[line.strip() for line in text.splitlines() if line.strip()]
 questions=[]
 for i,line in enumerate(lines,1):
  m=re.fullmatch(r'(\d+)[.)]\s+(.+)',line)
  if not m or int(m[1])!=i:raise ValueError('malformed numbered plan')
  questions.append(m[2])
 if not 1<=len(questions)<=4:raise ValueError('invalid plan count')
 return list(dict.fromkeys(questions))

def main():
 p=argparse.ArgumentParser();p.add_argument('--runtime',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--endpoint',default='http://127.0.0.1:9999/v1');a=p.parse_args()
 assert urlparse(a.endpoint).hostname in ('127.0.0.1','localhost','::1')
 rows=[json.loads(l) for l in a.runtime.read_text().splitlines() if l.strip()]
 assert len(rows)==1000 and all(set(r)=={'id','question'} for r in rows)
 from openai import OpenAI
 client=OpenAI(base_url=a.endpoint,api_key='local',max_retries=0,timeout=180)
 def one(r):
  path=a.output/'items'/(r['id']+'.json')
  if path.exists():
   x=json.loads(path.read_text());assert x['question']==r['question'] and x['prompt_sha256']==hashlib.sha256(PROMPT.template.encode()).hexdigest();return
  messages=[{'role':'user','content':PROMPT.substitute(question=r['question'])}]
  # Recover valid prior raw outputs without any new calls; preserve all attempts.
  previous=sorted((a.output/'requests').glob(r['id']+'-*.json'))
  for cached in previous:
   x=json.loads(cached.read_text())
   try:plan=parse(x['raw'])
   except ValueError:continue
   if not x.get('usage'):raise ValueError('missing cached usage')
   atomic(path,{'id':r['id'],'question':r['question'],'subqueries':plan,'prompt_sha256':hashlib.sha256(PROMPT.template.encode()).hexdigest(),'usage':x['usage'],'normalized_duplicates':True,'source_request':str(cached)});return
  # At most two new attempts per invocation, never overwrite prior requests.
  offset=len(previous)
  for attempt in range(2):
   response=client.chat.completions.create(model='Qwen3.5-9B-AWQ-4bit',messages=messages,temperature=0,max_tokens=600,extra_body={'enable_thinking':False,'chat_template_kwargs':{'enable_thinking':False}})
   raw=response.choices[0].message.content;usage=response.usage.model_dump() if response.usage else None
   atomic(a.output/'requests'/f'{r["id"]}-{offset+attempt}.json',{'messages':messages,'raw':raw,'usage':usage})
   if not usage:raise ValueError('missing usage')
   try:plan=parse(raw)
   except ValueError:
    if attempt==1:raise
    continue
   atomic(path,{'id':r['id'],'question':r['question'],'subqueries':plan,'prompt_sha256':hashlib.sha256(PROMPT.template.encode()).hexdigest(),'usage':usage});return
 with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:list(pool.map(one,rows))
 atomic(a.output/'subqueries.json',{r['question']:json.loads((a.output/'items'/(r['id']+'.json')).read_text())['subqueries'] for r in rows})
 atomic(a.output/'manifest.json',{'status':'complete','count':len(rows),'endpoint':a.endpoint,'model':'Qwen3.5-9B-AWQ-4bit','gold_exposed':False,'runtime_sha256':hashlib.sha256(a.runtime.read_bytes()).hexdigest()})
if __name__=='__main__':main()
