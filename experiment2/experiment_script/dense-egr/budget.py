"""Thread-safe actual inference guard; call reservation precedes every infer attempt."""
import threading

class BudgetedLLM:
 def __init__(self,client,limit):
  if not isinstance(limit,int) or limit<1:raise ValueError('positive call limit required')
  self.client=client;self.limit=limit;self.lock=threading.Lock();self.attempted=0;self.completed=0;self.prompt_tokens=0;self.completion_tokens=0;self.errors=0
 def __getattr__(self,key):return getattr(self.client,key)
 def infer(self,*args,**kwargs):
  with self.lock:
   if self.attempted>=self.limit:raise RuntimeError('declared model-call bound exhausted')
   self.attempted+=1
  try:
   result=self.client.infer(*args,**kwargs);meta=result[1]
   if not isinstance(meta,dict) or any(not isinstance(meta.get(k),int) or meta[k]<0 for k in ['prompt_tokens','completion_tokens']):raise RuntimeError('actual token usage missing or invalid')
   with self.lock:
    self.completed+=1;self.prompt_tokens+=meta['prompt_tokens'];self.completion_tokens+=meta['completion_tokens']
   return result
  except Exception:
   with self.lock:self.errors+=1
   raise
 def report(self):
  with self.lock:return dict(attempted=self.attempted,completed=self.completed,errors=self.errors,prompt_tokens=self.prompt_tokens,completion_tokens=self.completion_tokens,call_bound=self.limit)
