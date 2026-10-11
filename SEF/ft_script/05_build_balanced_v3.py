#!/usr/bin/env python3
"""Resample complete query groups with hop-balanced MuSiQue pairs.

Uses v2 query split boundaries and immutable train-only context pool read-only.
No evaluation Gold labels enter mining. Only holdout question IDs/text are read
for exclusion. Each completed mining batch is journaled and fsynced for resume.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path

import requests
import yaml
from pymilvus import MilvusClient
from sef_data_common import DATASET_ORDER, format_sef_input, has_answer_leakage, holdout_records, load_jsonl, normalized_text, stable_int, text_hash, write_jsonl, iter_records


from negative_quality import rejection_reason
from sef_input_length import InputLength


def title(text):
    return normalized_text(text.split('\n', 1)[0])


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=Path('SEF/dataset/versions/v2'))
    p.add_argument('--output',type=Path,default=Path('SEF/dataset/versions/v3'))
    p.add_argument('--bge-config',type=Path,default=Path(__file__).with_name('bge_m3_config.yaml'))
    p.add_argument('--seed',type=int,default=43)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    length_guard=InputLength()
    hold=holdout_records(Path('experiment/shared/00_1000_query'))
    source_index=a.source/'gold_context_index'
    index_manifest=json.loads((source_index/'manifest.json').read_text())
    if index_manifest['status']!='complete':raise ValueError('Source index incomplete')
    bge=yaml.safe_load(a.bge_config.read_text())['embedding']
    if bge['model']!=index_manifest['embedding']['model'] or int(bge['dimension'])!=index_manifest['embedding']['dim']:raise ValueError('Embedding model mismatch')
    config={'source':str(a.source.resolve()),'seed':a.seed,'format':'<question>{question}</question><context>{context}</context>',
            'hop_balance_unit':'pair_count','train_hop_pairs':{'2':6000,'3':6000,'4':6000},'validation_hop_pairs':{'2':664,'3':672,'4':664},
            'negative_policy':'dense weak negatives; exclude own complete gold, same titles/query, source train answer/aliases, near-duplicate gold via trigram containment >=0.6',
            'musique_gold_policy':'answerable=True source only; complete gold count must equal hop count',
            'input_length_policy':{'max_tokens':512,'includes':'full XML and BERT CLS/SEP','truncation':False,'overlength_positive_action':'skip entire query','tokenizer_sha256':hashlib.sha256(length_guard.path.read_bytes()).hexdigest()},
            'builder_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'index_manifest_sha256':hashlib.sha256((source_index/'manifest.json').read_bytes()).hexdigest(),'bge_config':bge}
    manifest_path=a.output/'build_config.json'
    if manifest_path.exists() and json.loads(manifest_path.read_text())!=config:raise ValueError('Resume config mismatch')
    manifest_path.write_text(json.dumps(config,indent=2))
    contexts={x['context_id']:x for x in load_jsonl(source_index/'gold_contexts.jsonl')}
    client=MilvusClient(uri=str(source_index/'gold_contexts.db'));collection=index_manifest['collection']
    # Preserve v2 question split membership but replace incomplete MuSiQue gold
    # from unanswerable variants with the original answerable record's full gold.
    raw_root=Path('/home/kaibo/ba-rag-paper/original_dataset')
    needed={}
    for split in ('train','validation'):
        for q in load_jsonl(a.source/'splits'/f'{split}_queries.jsonl'):
            needed[(q['dataset'],q['question_id'])]=True
    original={}
    for ds in DATASET_ORDER:
        for q in iter_records(raw_root,ds):
            if (ds,q['question_id']) in needed:original[(ds,q['question_id'])]=q
    all_selected={};audit={}
    for split in ('train','validation'):
        source_rows=load_jsonl(a.source/'splits'/f'{split}_queries.jsonl')
        by_bucket=collections.defaultdict(list);preselection_rejections=collections.Counter()
        for q in source_rows:
            complete=original.get((q['dataset'],q['question_id']))
            if complete is None:continue
            q={**q,**complete}
            if q['dataset']=='musique' and len({text_hash(c) for c in q['gold_contexts']})!=int(q['question_id'][0]):continue
            if f"{q['dataset']}:{q['question_id']}" in hold['ids'] or text_hash(q['question']) in hold['hashes'] or has_answer_leakage(q['question']):continue
            unique={}
            for c in q['gold_contexts']:
                if c.strip():unique.setdefault(text_hash(c),c)
            q={**q,'gold_contexts':list(unique.values()),'question_hash':text_hash(q['question'])}
            if not q['gold_contexts']:continue
            if any(not length_guard.fits(q['question'],c) for c in q['gold_contexts']):
                preselection_rejections[f"{q['dataset']}:positive_group_over512"]+=1;continue
            bucket=q['dataset'] if q['dataset']!='musique' else 'musique-'+q['question_id'][0]
            by_bucket[bucket].append(q)
        budgets={'hotpotqa':9000 if split=='train' else 1000,'two_wiki':9000 if split=='train' else 1000}
        budgets.update({f'musique-{h}':n//2 for h,n in (config['train_hop_pairs'] if split=='train' else config['validation_hop_pairs']).items()})
        journal=a.output/f'{split}-mined-groups.jsonl';done={}
        if journal.exists():
            for line in journal.read_text().splitlines():
                # Fail closed rather than silently use a corrupt/partial journal.
                x=json.loads(line);done[(x['dataset'],x['question_id'])]=x
        selected=[];failures=collections.Counter()
        with journal.open('a') as log:
            for bucket,target in budgets.items():
                remaining=target;rows=sorted(by_bucket[bucket],key=lambda q:stable_int(q['question_id'],a.seed))
                for start in range(0,len(rows),int(bge['batch_size'])):
                    if remaining==0:break
                    batch=rows[start:start+int(bge['batch_size'])]
                    new=[q for q in batch if (q['dataset'],q['question_id']) not in done and len(q['gold_contexts'])<=remaining]
                    vectors={}
                    if new:
                        resp=requests.post(bge['api_base'].rstrip('/')+'/embeddings',json={'model':bge['model'],'input':[q['question'] for q in new],'encoding_format':'float'},timeout=int(bge['timeout_seconds']))
                        resp.raise_for_status();data=sorted(resp.json()['data'],key=lambda x:x['index'])
                        if len(data)!=len(new) or [x['index'] for x in data]!=list(range(len(new))):raise ValueError('Embedding response cardinality/order mismatch')
                        for q,x in zip(new,data):vectors[(q['dataset'],q['question_id'])]=x['embedding']
                    for q in batch:
                        key=(q['dataset'],q['question_id']);m=len(q['gold_contexts'])
                        if m>remaining or remaining==0:continue
                        group=done.get(key)
                        if group is None:
                            excluded={text_hash(c) for c in q['gold_contexts']};titles={title(c) for c in q['gold_contexts']};neg=[]
                            for topk in (50,200,1000):
                                hits=client.search(collection_name=collection,data=[vectors[key]],limit=topk,output_fields=['dataset','question_id','context_hash'],search_params={'metric_type':'COSINE'})[0]
                                neg=[];seen=set()
                                for hit in hits:
                                    source=contexts[str(hit['id'])];h=source['context_hash']
                                    if h in excluded or h in seen or title(source['context']) in titles or (source['dataset']==q['dataset'] and source['question_id']==q['question_id']):continue
                                    if not length_guard.fits(q['question'],source['context']):
                                        failures['negative_over512']+=1;continue
                                    reason=rejection_reason(source['context'],q['gold_contexts'],q['answer_aliases'])
                                    if reason:
                                        failures[reason]+=1;continue
                                    seen.add(h);neg.append({'context':source['context'],'context_hash':h,'source_context_id':source['context_id'],'source_dataset':source['dataset'],'score':float(hit['distance'])})
                                    if len(neg)==m:break
                                if len(neg)==m:break
                            if len(neg)!=m:failures['insufficient_negatives']+=1;continue
                            group={**q,'negatives':neg,'bucket':bucket};done[key]=group
                            log.write(json.dumps(group,ensure_ascii=False)+'\n')
                        if len(group['negatives'])!=m:raise ValueError('Journal violates complete query grouping')
                        if any(not length_guard.fits(q['question'],c) for c in q['gold_contexts']) or any(not length_guard.fits(q['question'],n['context']) for n in group['negatives']):raise ValueError('Journal contains overlength input; cannot resume incompatible data')
                        selected.append(group);remaining-=m
                    log.flush();os.fsync(log.fileno())
                    print(f'{split} {bucket}: positive pairs {target-remaining}/{target}',flush=True)
                if remaining:raise ValueError(f'Cannot fill {split}/{bucket} without cutting query groups: short {remaining}')
        pairs=[]
        for q in selected:
            for label,items in ((1,[{'context':c} for c in q['gold_contexts']]),(0,q['negatives'])):
                for i,item in enumerate(items):
                    c=item['context'];row={'pair_id':f"{q['dataset']}/{q['question_id']}/{label}/{i}",'dataset':q['dataset'],'question_id':q['question_id'],'question_hash':q['question_hash'],'split':split,'query':q['question'],'context':c,'context_hash':text_hash(c),'input_text':format_sef_input(q['question'],c),'label':label}
                    if q['dataset']=='musique':row['hop']=int(q['question_id'][0])
                    if label==0:row.update({'negative_source_context_id':item['source_context_id'],'negative_source_dataset':item['source_dataset'],'negative_dense_score':item['score'],'label_semantics':'unannotated_non_gold_weak_negative'})
                    row['input_tokens']=length_guard.text_length(row['input_text'])
                    if row['input_tokens']>512:raise ValueError('Overlength input reached output')
                    pairs.append(row)
        pairs.sort(key=lambda x:stable_int(x['pair_id'],a.seed))
        pairdir=a.output/'pairs';write_jsonl(pairdir/f'{split}.jsonl',pairs)
        write_jsonl(a.output/'splits'/f'{split}_queries.jsonl',selected)
        counts=collections.Counter((x['dataset'],x['label']) for x in pairs)
        assert len(pairs)==(54000 if split=='train' else 6000)
        assert len({(x['dataset'],x['question_id']) for x in selected})==len(selected)
        all_selected[split]={x['question_hash'] for x in selected}
        audit[split]={'counts':{str(k):v for k,v in counts.items()},'queries':len(selected),'hop_pairs':dict(collections.Counter(x.get('hop') for x in pairs if x['dataset']=='musique')),'hop_queries':dict(collections.Counter(int(x['question_id'][0]) for x in selected if x['dataset']=='musique')),'mining_failures':dict(failures),'preselection_rejections':dict(preselection_rejections),'max_input_tokens':max(x['input_tokens'] for x in pairs)}
    assert not all_selected['train']&all_selected['validation']
    result={'version':'v3','status':'complete','configuration':config,'model_input_protocol':{'format':config['format'],'field':'input_text','labels':{'1':'current query gold context','0':'dense non-gold weak negative'}},'audit':audit,'assertions':{'complete_gold_groups':True,'query_positive_negative_equal':True,'holdout_question_ids_and_hashes_excluded':True,'train_validation_question_hashes_disjoint':True},'source_index_read_only_reuse':str(source_index.resolve())}
    (a.output/'pairs'/'manifest.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2),flush=True);client.close()

if __name__=='__main__':main()
