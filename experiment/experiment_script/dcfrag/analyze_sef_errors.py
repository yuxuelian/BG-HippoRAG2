#!/usr/bin/env python3
"""Offline paired error attribution; no inference or threshold optimization."""
import argparse,json,hashlib,statistics
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
from transformers import AutoTokenizer
ROOT=Path(__file__).resolve().parents[3]


def gold_evidence(dataset):
 result={}
 for line in (ROOT/'experiment/shared/00_1000_query'/f'{dataset}.official_gold_evidence.jsonl').open():
  row=json.loads(line);block=row.get('gold_evidence') or row.get('official_evidence') or {}
  result[row['id']]={'chunk-'+hashlib.md5(f"{e['title']}\n{e['text']}".encode()).hexdigest() for e in block.get('evidence',[])}
 return result

def avg(values):return statistics.mean(values) if values else None

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args();root=a.root.resolve()
 tokenizer=AutoTokenizer.from_pretrained(ROOT/'SEF/model/bert-base-uncased',local_files_only=True)
 summary={};examples=[]
 for ds in ('hotpotqa','two_wiki','musique'):
  gold=gold_evidence(ds);contexts={}
  for line in (ROOT/'experiment/shared/01_corpora'/ds/'corpus.jsonl').open():
   x=json.loads(line);text=x['content'];contexts['chunk-'+hashlib.md5(text.encode()).hexdigest()]=text
  for base,arm in [('native20','native20-sef'),('dcd-all','dcd-sef')]:
   before={x['query_id']:x for x in map(json.loads,(root/'full'/base/ds/'per-query-metrics.jsonl').read_text().splitlines())}
   after={x['query_id']:x for x in map(json.loads,(root/'full'/arm/ds/'per-query-metrics.jsonl').read_text().splitlines())}
   groups=defaultdict(list);probs=defaultdict(list);score_bins=defaultdict(Counter);hop_groups=defaultdict(list);trunc=defaultdict(Counter)
   for path in (root/'full'/arm/ds/'results').glob('*.json'):
    x=json.loads(path.read_text());qid=x['query_id'];g=gold[qid];pre=set(x['merged_passage_keys']);post=set(x.get('final_context_passage_keys',x.get('sef_filtered_passage_keys',[])));removed=(pre-post)&g
    d=after[qid]['answer']['token_f1']-before[qid]['answer']['token_f1'];lost=bool(removed)
    group='gold_removed' if lost else 'no_gold_removed';groups[group].append(d)
    bfull=g<=pre;afull=g<=post
    if bfull and not afull:groups['full_chain_broken'].append(d)
    hop=qid.split('__')[0] if ds=='musique' else 'all';hop_groups[hop].append({'delta':d,'lost':lost,'chain_broken':bfull and not afull})
    for score in x['sef_scores']:
     key=score['passage_key'];prob=score['probability'];isgold=key in g;kind='gold' if isgold else 'non_gold';probs[kind].append(prob)
     binname='below_0.1' if prob<.1 else '0.1_to_0.3' if prob<.3 else '0.3_to_0.5' if prob<.5 else 'above_0.5';score_bins[kind][binname]+=1
     if isgold:
      text=contexts.get(key)
      if text is None:trunc['mapping']['missing']+=1;continue
      length=len(tokenizer(f'<question>{x["question"]}</question><context>{text}</context>',truncation=False)['input_ids'])
      lengthgroup='over_512' if length>512 else 'within_512';trunc[lengthgroup]['total']+=1;trunc[lengthgroup]['removed']+=key not in post
      if lost and d<0 and key in removed and len([e for e in examples if e['dataset']==ds and e['arm']==arm])<10:
       examples.append({'dataset':ds,'arm':arm,'query_id':qid,'question':x['question'],'before_answer':before[qid]['answer'],'after_answer':after[qid]['answer'],'f1_delta':d,'removed_gold_key':key,'probability':prob,'input_tokens':length,'context_excerpt':text[:1800]})
   summary[f'{ds}/{arm}']={'groups':{k:{'n':len(v),'mean_f1_delta':avg(v),'regressed':sum(d<0 for d in v),'improved':sum(d>0 for d in v),'equal':sum(d==0 for d in v),'sum_f1_delta':sum(v)} for k,v in groups.items()},
      'score_bins':{k:dict(v) for k,v in score_bins.items()},'score_quantiles':{k:{str(q):float(np.quantile(v,q)) for q in (.05,.1,.25,.5,.75,.9,.95)} for k,v in probs.items()},
      'gold_truncation':{k:dict(v) for k,v in trunc.items()},'hop_groups':{k:{'n':len(v),'mean_f1_delta':avg([x['delta'] for x in v]),'queries_with_gold_removed':sum(x['lost'] for x in v),'full_chains_broken':sum(x['chain_broken'] for x in v)} for k,v in hop_groups.items()}}
 # Training source query/pair distributions and label counts (no model calls).
 training={}
 for split in ('train','validation'):
  counts=Counter();hops=Counter();queries=set()
  for line in (ROOT/'SEF/dataset/versions/v2/pairs'/f'{split}.jsonl').open():
   x=json.loads(line);counts[(x['dataset'],x['label'])]+=1;queries.add((x['dataset'],x['question_id']))
   if x['dataset']=='musique':hops[(x['question_id'].split('__')[0],x['label'])]+=1
  training[split]={'labels':{str(k):v for k,v in counts.items()},'musique_hop_labels':{str(k):v for k,v in hops.items()},'queries':len(queries)}
 out=root/'collected-metrics';out.mkdir(exist_ok=True)
 (out/'sef-error-attribution.json').write_text(json.dumps({'summary':summary,'training_distribution':training,'examples':examples},ensure_ascii=False,indent=2))
 print(json.dumps({'summary':summary,'training_distribution':training},indent=2))
if __name__=='__main__':main()
