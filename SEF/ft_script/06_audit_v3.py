#!/usr/bin/env python3
"""Full structural audit plus reproducible stratified samples, without model calls."""
import json,random,collections,hashlib
from pathlib import Path
from sef_data_common import load_jsonl,holdout_records,text_hash,format_sef_input,has_answer_leakage,iter_records


from negative_quality import rejection_reason


def audit(root):
 root=Path(root);hold=holdout_records(Path('experiment/shared/00_1000_query'));out={};sets={};samples=[]
 musique_gold={q['question_id']:{text_hash(c) for c in q['gold_contexts']} for q in iter_records(Path('/home/kaibo/ba-rag-paper/original_dataset'),'musique')}
 for split,expected in [('train',54000),('validation',6000)]:
  rows=load_jsonl(root/'pairs'/f'{split}.jsonl');queries=load_jsonl(root/'splits'/f'{split}_queries.jsonl');byq=collections.defaultdict(list)
  source={(q['dataset'],q['question_id']):q for q in queries};counts=collections.Counter();hops=collections.Counter()
  assert len(rows)==expected and len({r['pair_id'] for r in rows})==expected
  for r in rows:
   key=(r['dataset'],r['question_id']);q=source[key]
   assert r['split']==split and r['label'] in (0,1)
   assert r['input_text']==format_sef_input(r['query'],r['context'])
   assert r['query']==q['question'] and r['question_hash']==text_hash(r['query'])
   assert f'{key[0]}:{key[1]}' not in hold['ids'] and r['question_hash'] not in hold['hashes']
   assert not has_answer_leakage(r['query']) and r['context_hash']==text_hash(r['context'])
   byq[key].append(r);counts[(r['dataset'],r['label'])]+=1
   if r['dataset']=='musique':hops[r['hop']]+=1
  for key,items in byq.items():
   gold={text_hash(c) for c in source[key]['gold_contexts']}
   if key[0]=='musique':assert gold==musique_gold[key[1]] and len(gold)==int(key[1][0])
   pos=[r for r in items if r['label']==1];neg=[r for r in items if r['label']==0]
   assert len(pos)==len(neg)==len(gold) and {r['context_hash'] for r in pos}==gold
   assert len({r['context_hash'] for r in neg})==len(neg)
   assert all(rejection_reason(r['context'],source[key]['gold_contexts'],source[key]['answer_aliases']) is None for r in neg)
   titles={c.split('\n',1)[0].casefold().strip() for c in source[key]['gold_contexts']}
   assert all(r['context_hash'] not in gold and r['context'].split('\n',1)[0].casefold().strip() not in titles for r in neg)
  assert all(counts[(ds,label)]==expected//6 for ds in ('hotpotqa','two_wiki','musique') for label in (0,1))
  assert dict(hops)==({2:6000,3:6000,4:6000} if split=='train' else {2:664,3:672,4:664})
  sets[split]={r['question_hash'] for r in rows}
  rng=random.Random(43)
  for ds,hop in [('hotpotqa',None),('two_wiki',None),('musique',2),('musique',3),('musique',4)]:
   for label in (0,1):
    pool=[r for r in rows if r['dataset']==ds and r['label']==label and (hop is None or r['hop']==hop)]
    samples.extend(rng.sample(pool,min(3,len(pool))))
  out[split]={'pairs':len(rows),'queries':len(byq),'label_counts':{str(k):v for k,v in counts.items()},'hop_pairs':dict(hops),'sha256':hashlib.sha256((root/'pairs'/f'{split}.jsonl').read_bytes()).hexdigest()}
 assert not sets['train']&sets['validation']
 report={'status':'passed','structural_quality_passed':True,'semantic_negative_quality':'weak-label exclusion only; not independently verified irrelevance','test_set_created':False,'splits':out,'sample_count':len(samples),'assertions':['complete query gold groups','per query 1:1','dataset and hop quotas','XML input integrity','holdout ID/hash exclusion','train validation query separation','same-title and own-gold negatives excluded']}
 (root/'audit.json').write_text(json.dumps(report,indent=2));(root/'audit-samples.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in samples))
 return report

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('SEF/dataset/versions/v3'));a=p.parse_args();print(json.dumps(audit(a.root),indent=2))
