#!/usr/bin/env python3
"""Prepare fixed dev corpora from all source contexts, not gold-selected passages.
No model/API calls. Original supporting labels/answers are offline sidecars only.
"""
import argparse
import hashlib
import json
from pathlib import Path
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
RAW = Path('/home/kaibo/ba-rag-paper/original_dataset')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))


def join(title, sentences):
    return str(title) + '\n' + ' '.join(str(s).strip() for s in sentences if str(s).strip())


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to((ROOT/'experiment/experiment_results').resolve()) or out.exists():
        raise ValueError('Use fresh experiment-owned output')
    selection_path = ROOT/'experiment/experiment_results/sef-threshold-development/inputs/runtime.json'
    fixed = json.loads(selection_path.read_text())
    byds = {ds: [r for r in fixed if r['dataset'] == ds] for ds in ('hotpotqa','two_wiki','musique')}
    groups = {(r['dataset'], r['question_id']): r for r in [json.loads(l) for l in
              (ROOT/'SEF/dataset/versions/v4/splits/validation_queries.jsonl').read_text().splitlines()]}
    wanted = {ds: {r['id'][len(ds)+1:] for r in byds[ds]} for ds in byds}
    sources = {ds: {} for ds in byds}
    for path in sorted((RAW/'hotpot_qa/fullwiki').glob('train-*.parquet')):
        for r in pq.read_table(path).to_pylist():
            if str(r['id']) in wanted['hotpotqa']:
                sources['hotpotqa'][str(r['id'])] = [join(t,s) for t,s in zip(r['context']['title'], r['context']['sentences'])]
    for r in json.loads((RAW/'2wikimultihopqa/train.json').read_text()):
        if str(r['_id']) in wanted['two_wiki']:
            sources['two_wiki'][str(r['_id'])] = [join(t,s) for t,s in r['context']]
    for line in (RAW/'musique/musique_full_v1.0_train.jsonl').open():
        r = json.loads(line)
        if r.get('answerable') is True and str(r['id']) in wanted['musique']:
            sources['musique'][str(r['id'])] = [join(x.get('title',''),[x.get('paragraph_text','')]) for x in r['paragraphs']]
    report = {'scope':'fixed validation questions; union of all original contexts including distractors',
              'test_corpus_reused':False,'gold_selected_corpus':False,'no_model_calls':True,
              'registered_selection_sha256':sha(selection_path),'datasets':{}}
    for ds in byds:
        if set(sources[ds]) != wanted[ds]:
            raise ValueError('Missing official query records: ' + ds)
        seen = set(); corpus=[]; runtime=[]; labels=[]
        for item in byds[ds]:
            qid=item['id'][len(ds)+1:]; g=groups[(ds,qid)]
            if g['question'] != item['question']:
                raise ValueError('Question mismatch')
            contexts=sources[ds][qid]
            if not set(g['gold_contexts']) <= set(contexts):
                raise ValueError('Source complete gold absent from original context')
            # Corpus membership uses all source passages, not their supporting labels.
            for text in contexts:
                if text not in seen:
                    seen.add(text); corpus.append({'content':text})
            runtime.append({'id':item['id'],'question':item['question']})
            labels.append({'id':item['id'],'answer_aliases':g['answer_aliases'],
                           'gold_passages':g['gold_contexts']})
        folder=out/ds
        dump(folder/'corpus.jsonl',corpus);dump(folder/'runtime.jsonl',runtime)
        dump(folder/'gold-offline-only.jsonl',labels)
        report['datasets'][ds]={'queries':len(runtime),'unique_passages':len(corpus),
             'gold_passage_occurrences':sum(len(x['gold_passages']) for x in labels),
             'all_gold_in_corpus':True,
             'files':{f:sha(folder/f) for f in ('corpus.jsonl','runtime.jsonl','gold-offline-only.jsonl')}}
    out.mkdir(parents=True,exist_ok=True)
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
