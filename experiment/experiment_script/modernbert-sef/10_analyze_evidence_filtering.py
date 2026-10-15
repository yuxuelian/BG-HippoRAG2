#!/usr/bin/env python3
"""Offline candidate coverage/filter costs from ModernBERT success items, no API."""
import argparse, hashlib, json
from pathlib import Path
ROOT = next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def main():
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--dataset',choices=('hotpotqa','two_wiki','musique'),required=True);p.add_argument('--arm',default='dcd-dense-sef');a=p.parse_args()
    owner=ROOT/'experiment/experiment_results'/a.run_id
    if Path(__file__).resolve().parent != owner/'scripts':raise ValueError('Owned script copy only')
    folder=owner/a.dataset/a.arm
    canonical=[json.loads(l)['id'] for l in (ROOT/'experiment/shared/01_corpora'/a.dataset/'runtime.jsonl').read_text().splitlines() if l.strip()]
    if len(canonical)!=1000 or len(set(canonical))!=1000:raise ValueError('Canonical identity')
    gold={}
    for l in (ROOT/'experiment/shared/00_1000_query'/f'{a.dataset}.official_gold_evidence.jsonl').read_text().splitlines():
        r=json.loads(l);b=r.get('gold_evidence') or r.get('official_evidence')
        gold[r['id']]={'chunk-'+hashlib.md5(f'{e["title"]}\n{e["text"]}'.encode()).hexdigest() for e in b['evidence']}
    per=[]
    for q in canonical:
        r=json.loads((folder/'items'/f'{q}.json').read_text())
        if r['status']!='success' or r['query_id']!=q:raise ValueError('Invalid item')
        pre=set(r['pool']);post=set(r['keys']);g=gold[q]
        if not g or not post<=pre:raise ValueError('Invalid evidence')
        per.append({'id':q,'pre_k':len(pre),'post_k':len(post),'pre_er':len(pre&g)/len(g),'post_er':len(post&g)/len(g),
            'pre_fcr':int(g<=pre),'post_fcr':int(g<=post),'chain_broken':int(g<=pre and not g<=post),
            'hit_gold':len(pre&g),'removed_gold':len((pre-post)&g),'removed_non_gold':len((pre-post)-g)})
    out={'n':1000,'source':str(folder),'means':{k:sum(r[k] for r in per)/1000 for k in per[0] if k!='id'},'per_item':per}
    out['hit_gold_deletion_rate']=sum(r['removed_gold'] for r in per)/sum(r['hit_gold'] for r in per)
    dest=folder/'evidence-filtering-audit.json'
    if dest.exists():raise FileExistsError('Preserve existing analysis')
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');print(dest)
if __name__=='__main__':main()
