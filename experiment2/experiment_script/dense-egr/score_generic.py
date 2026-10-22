"""Gold-side offline scoring of finalized full or smoke runtime items: EM, token F1, evidence coverage.
Never imports runtime code or sends prompts/models; Gold stays in this evaluator.
"""
import argparse,json,re,collections,hashlib,statistics
from pathlib import Path
from common import OUTPUT,atomic

def norm(s):return ' '.join(re.sub(r'[^a-z0-9 ]',' ',str(s).lower()).split())
def tokens(s):return norm(s).split()
def em(pred,answers):return int(any(norm(pred)==norm(a) for a in answers))
def f1(pred,answers):
 p=tokens(pred)
 if not p:return 0.
 best=0.
 for answer in answers:
  a=tokens(answer);overlap=sum((collections.Counter(p)&collections.Counter(a)).values())
  score=0. if not overlap else 2*overlap/(len(p)+len(a));best=max(best,score)
 return best
def md5(title,text):return 'chunk-'+hashlib.md5((title+'\n'+text).encode()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--gold',type=Path,required=True);ap.add_argument('--name',required=True);ap.add_argument('--count',type=int,required=True);a=ap.parse_args()
 manifest=json.loads((a.run/'run-manifest.json').read_text());assert manifest['status']=='complete' and manifest['completed']==a.count
 gold={x['id']:x for x in map(json.loads,a.gold.read_text().splitlines())};items=[]
 for f in sorted((a.run/'items').glob('*.json')):
  x=json.loads(f.read_text());g=gold[x['id']];e=g['gold_evidence']['evidence'];ids={md5(v['title'],v['text']) for v in e};assert ids
  initial=set(x['initial_context_ids']);final=set(x['context_ids']);items.append({'id':x['id'],'dataset':manifest['dataset'],'condition':manifest['arm'],'em':em(x['answer'],g['answers']),'token_f1':f1(x['answer'],g['answers']),'gold_context_ids':sorted(ids),'initial_context_ids':x['initial_context_ids'],'context_ids':x['context_ids'],'initial_complete':ids<=initial,'final_complete':ids<=final,'initial_recall':len(ids&initial)/len(ids),'final_recall':len(ids&final)/len(ids),'routed':bool(x['metadata'].get('egr_chain_called')),'prompt_tokens':x['metadata'].get('prompt_tokens',0),'completion_tokens':x['metadata'].get('completion_tokens',0),'calls':1,'elapsed_seconds':x['elapsed_seconds']})
 assert len(items)==a.count and len({x['id'] for x in items})==a.count
 def avg(k):return statistics.mean(x[k] for x in items)
 summary={'dataset':manifest['dataset'],'condition':manifest['arm'],'n':a.count,'em':avg('em'),'token_f1':avg('token_f1'),'initial_recall':avg('initial_recall'),'final_recall':avg('final_recall'),'initial_fcr':avg('initial_complete'),'final_fcr':avg('final_complete'),'routed_rate':avg('routed'),'runtime_qa_usage':manifest['qa_usage'],'runtime_retrieval_usage':manifest['retrieval_usage'],'gold_exposed_to_models':False}
 out=OUTPUT/'scored'/a.name/manifest['dataset']/manifest['arm'];out.mkdir(parents=True,exist_ok=True)
 item_text=''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in items)
 if (out/'summary.json').exists():
  assert json.loads((out/'summary.json').read_text())==summary, 'existing score differs from recomputation'
  assert (out/'items.jsonl').read_text()==item_text, 'existing scored items differ'
  print('Verified existing scores:',out);return
 atomic(out/'summary.json',summary);(out/'items.jsonl').write_text(item_text);print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
