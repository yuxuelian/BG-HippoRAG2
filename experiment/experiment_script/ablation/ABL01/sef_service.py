#!/usr/bin/env python3
"""Local ModernBERT SEF inference service with lazy loading and dynamic batching.

Clients use HTTP only and never load ModernBERT weights. Inputs are validated at
2048 tokens and are not silently truncated; malformed/overlength requests fail.
"""
from __future__ import annotations
import argparse, json, queue, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def args():
    p=argparse.ArgumentParser()
    p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=12003)
    p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--device',default='cuda:0')
    p.add_argument('--max-length',type=int,default=2048);p.add_argument('--batch-size',type=int,default=4)
    p.add_argument('--batch-wait-ms',type=int,default=100);p.add_argument('--idle-unload-seconds',type=int,default=120)
    return p.parse_args()

class Engine:
    def __init__(self,a):
        self.a=a;self.q=queue.Queue();self.lock=threading.Lock();self.model=None;self.tokenizer=None
        self.last_request=time.monotonic();self.empty_since=time.monotonic();self.shutdown_callback=None;self.requests=0;self.batches=0;self.batch_sizes=[];self.running=True
        self.worker=threading.Thread(target=self._worker,daemon=True);self.worker.start()
    def _load(self):
        if self.model is not None:return
        import torch
        from transformers import AutoModelForSequenceClassification,AutoTokenizer
        self.tokenizer=AutoTokenizer.from_pretrained(self.a.checkpoint,local_files_only=True)
        if self.tokenizer.model_max_length < self.a.max_length:raise ValueError('Tokenizer max length below service limit')
        self.model=AutoModelForSequenceClassification.from_pretrained(self.a.checkpoint,local_files_only=True,attn_implementation='sdpa').to(self.a.device).eval()
        self.torch=torch
    def _unload(self):
        if self.model is None:return
        self.model=None;self.tokenizer=None;self.empty_since=time.monotonic()
        self.torch.cuda.empty_cache()
    def _worker(self):
        while self.running:
            try:first=self.q.get(timeout=1.0)
            except queue.Empty:
                now=time.monotonic()
                if self.model is not None and now-self.last_request>=self.a.idle_unload_seconds:self._unload()
                elif self.model is None and now-self.empty_since>=self.a.idle_unload_seconds:
                    self.running=False
                    if self.shutdown_callback:threading.Thread(target=self.shutdown_callback,daemon=True).start()
                continue
            batch=[first];end=time.monotonic()+self.a.batch_wait_ms/1000
            while len(batch)<self.a.batch_size:
                try:batch.append(self.q.get(timeout=max(0,end-time.monotonic())))
                except queue.Empty:break
            try:
                with self.lock:
                    self._load();tokens=self.tokenizer([x['input_text'] for x in batch],padding=True,truncation=False,return_tensors='pt')
                    if tokens['input_ids'].shape[1] > self.a.max_length:raise ValueError('Input exceeds 2048 tokens; caller must apply the registered policy')
                    tokens={k:v.to(self.a.device) for k,v in tokens.items()}
                    with self.torch.no_grad(): probs=self.torch.softmax(self.model(**tokens).logits,dim=-1)[:,1].detach().cpu().tolist()
                self.batches+=1;self.requests+=len(batch);self.batch_sizes.append(len(batch));self.last_request=time.monotonic()
                for item,prob in zip(batch,probs): item['response']={'candidate_id':item['candidate_id'],'probability':float(prob),'model_checkpoint':str(self.a.checkpoint),'score_semantics':'P(relevant_context|xml_tagged_query_context)','device':self.a.device};item['event'].set()
            except Exception as e:
                for item in batch:item['error']=repr(e);item['event'].set()
    def score(self,candidate_id,input_text,timeout):
        item={'candidate_id':candidate_id,'input_text':input_text,'event':threading.Event()};self.q.put(item)
        if not item['event'].wait(timeout):raise TimeoutError('SEF scoring request timed out')
        if 'error'in item:raise RuntimeError(item['error'])
        return item['response']
    def status(self):
        return {'status':'ok','model_type':'modernbert','max_length':self.a.max_length,'loaded':self.model is not None,'checkpoint':str(self.a.checkpoint),'device':self.a.device,'queue_size':self.q.qsize(),'requests':self.requests,'batches':self.batches,'recent_batch_sizes':self.batch_sizes[-20:],'dynamic_batching':{'max_wait_ms':self.a.batch_wait_ms,'max_batch_size':self.a.batch_size},'idle_unload_seconds':self.a.idle_unload_seconds}

class Handler(BaseHTTPRequestHandler):
    engine:Engine=None
    def _json(self,status,payload):
        data=json.dumps(payload).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path=='/status':self._json(200,self.engine.status())
        else:self._json(404,{'error':'not found'})
    def do_POST(self):
        try:
            body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
            if self.path=='/score':
                if set(('candidate_id','input_text'))-set(body):raise ValueError('candidate_id and input_text are required')
                self._json(200,self.engine.score(str(body['candidate_id']),str(body['input_text']),float(body.get('timeout_seconds',30))))
            elif self.path=='/shutdown':
                self._json(200,{'status':'shutting_down'});self.engine.running=False;threading.Thread(target=self.server.shutdown,daemon=True).start()
            else:self._json(404,{'error':'not found'})
        except Exception as e:self._json(400,{'error':repr(e)})
    def log_message(self,*_):pass

def main():
    a=args();a.checkpoint=a.checkpoint.resolve();Handler.engine=Engine(a);server=ThreadingHTTPServer((a.host,a.port),Handler);Handler.engine.shutdown_callback=server.shutdown
    try:server.serve_forever()
    finally:Handler.engine.running=False;Handler.engine._unload();server.server_close()
if __name__=='__main__':main()
