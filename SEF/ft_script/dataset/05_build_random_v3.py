#!/usr/bin/env python3
"""Train/dev-only Random-negative control matched exactly to v3 gold/query groups.

Reads the v3 training-derived context pool. No model/API calls. Same XML/512-token,
answer-alias/near-duplicate/same-title exclusions, class balance and hop quotas.
"""
import argparse,collections,hashlib,json,random
from pathlib import Path
from sef_data_common import load_jsonl,format_sef_input,text_hash,stable_int,write_jsonl,normalized_text,holdout_records
from negative_quality import rejection_reason
from sef_input_length import InputLength


def sample_negatives(question,pool,count,seed,length_guard,max_draws=10000):
    rng=random.Random(seed);excluded={text_hash(c) for c in question['gold_contexts']};titles={normalized_text(c.split('\n',1)[0]) for c in question['gold_contexts']}
    used=set();result=[];reject=collections.Counter()
    for _ in range(max_draws):
        source=pool[rng.randrange(len(pool))];ctx=source['context'];h=source['context_hash']
        if h in excluded or h in used:reject['own_gold_or_duplicate']+=1;continue
        if source['dataset']==question['dataset'] and source['question_id']==question['question_id']:reject['same_query']+=1;continue
        if normalized_text(ctx.split('\n',1)[0]) in titles:reject['same_title']+=1;continue
        if not length_guard.fits(question['question'],ctx):reject['over512']+=1;continue
        reason=rejection_reason(ctx,question['gold_contexts'],question['answer_aliases'])
        if reason:reject[reason]+=1;continue
        used.add(h);result.append(source)
        if len(result)==count:return result,dict(reject)
    raise ValueError(f'Cannot fill random negatives for {question["question_id"]}; never cut positives or change queries')


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Path('SEF/dataset/versions/v3'));p.add_argument('--output',type=Path,required=True);p.add_argument('--seed',type=int,default=43);a=p.parse_args()
    if a.output.exists():raise FileExistsError('Preserve control dataset; choose new version')
    manifest=json.loads((a.source/'pairs/manifest.json').read_text());assert manifest['status']=='complete'
    pool=load_jsonl(a.source/'gold_context_index/gold_contexts.jsonl');assert pool and all(r['split']=='train' for r in pool)
    hold=holdout_records(Path('experiment/shared/00_1000_query'));length=InputLength();counts={};all_questions={}
    # Prepare everything before publishing output; no half-filled control should be used for training.
    prepared={}
    for split in ('train','validation'):
        groups=load_jsonl(a.source/'splits'/f'{split}_queries.jsonl');original=load_jsonl(a.source/'pairs'/f'{split}.jsonl');byq=collections.defaultdict(list)
        for row in original:byq[(row['dataset'],row['question_id'])].append(row)
        rows=[];rejects=collections.Counter()
        for q in groups:
            key=(q['dataset'],q['question_id']);assert f'{key[0]}:{key[1]}' not in hold['ids'] and q['question_hash'] not in hold['hashes']
            pos=[r for r in byq[key] if r['label']==1];oldneg=[r for r in byq[key] if r['label']==0]
            assert len(pos)==len(oldneg)==len(q['gold_contexts'])
            neg,rej=sample_negatives(q,pool,len(pos),stable_int(f'{split}:{key}',a.seed),length);rejects.update(rej)
            rows.extend(pos) # positive rows preserved byte-for-field, including IDs and input text
            for old,ctx in zip(oldneg,neg):
                new={k:v for k,v in old.items() if not k.startswith('negative_')}
                new.update({'context':ctx['context'],'context_hash':ctx['context_hash'],'input_text':format_sef_input(q['question'],ctx['context']),
                            'input_tokens':length.pair_length(q['question'],ctx['context']),'negative_source_context_id':ctx['context_id'],'negative_source_dataset':ctx['dataset'],'negative_strategy':'random_train_context_occurrence','label_semantics':'unannotated_non_gold_weak_negative'})
                rows.append(new)
        rows.sort(key=lambda r:stable_int(r['pair_id'],a.seed));assert len(rows)==len(original)
        assert {(r['dataset'],r['question_id'],r['label']) for r in rows}=={(r['dataset'],r['question_id'],r['label']) for r in original}
        all_questions[split]={r['question_hash'] for r in rows};prepared[split]=rows
        counts[split]={'pairs':len(rows),'label_counts':{str(k):v for k,v in collections.Counter((r['dataset'],r['label']) for r in rows).items()},'reject_counts':dict(rejects)}
    assert not all_questions['train']&all_questions['validation']
    a.output.mkdir(parents=True);pairs=a.output/'pairs'
    for split,rows in prepared.items():write_jsonl(pairs/f'{split}.jsonl',rows)
    result={'status':'complete','control':'random versus v3 dense negatives','seed':a.seed,'source':str(a.source.resolve()),'source_manifest_sha256':hashlib.sha256((a.source/'pairs/manifest.json').read_bytes()).hexdigest(),
            'model_input_protocol':manifest['model_input_protocol'],'counts':counts,'positive_rows_unchanged':True,'query_split_unchanged':True,'hop_quotas_unchanged':True,
            'sampling_unit':'context occurrence, not unique text; source pool occurrence multiplicity preserved','training_started':False}
    (pairs/'manifest.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
