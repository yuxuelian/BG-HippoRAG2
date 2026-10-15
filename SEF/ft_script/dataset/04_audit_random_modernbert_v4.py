#!/usr/bin/env python3
"""Audit Random v4 labels/length/isolation and exact matching to Dense v4."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from sef_data_common import load_jsonl


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, default=Path('SEF/dataset/controls/v4-random-negatives-seed43'))
    a = p.parse_args()
    manifest = json.loads((a.root / 'pairs/manifest.json').read_text())
    source = Path(manifest['source'])
    if hashlib.sha256((source / 'pairs/manifest.json').read_bytes()).hexdigest() != manifest['source_manifest_sha256']:
        raise ValueError('Dense source manifest changed')
    for split in ('train', 'validation'):
        dense = {r['pair_id']: r for r in load_jsonl(source / 'pairs' / f'{split}.jsonl')}
        random = {r['pair_id']: r for r in load_jsonl(a.root / 'pairs' / f'{split}.jsonl')}
        if dense.keys() != random.keys():
            raise ValueError('Pair identity mismatch')
        for key, d in dense.items():
            r = random[key]
            if d['label'] == 1 and d != r:
                raise ValueError('Positive sample changed')
            for field in ('dataset', 'question_id', 'question_hash', 'split', 'query', 'label'):
                if d[field] != r[field]:
                    raise ValueError('Matching field changed: ' + field)
            if r['label'] == 0 and ('negative_dense_score' in r or r.get('negative_strategy') != 'random_train_context_occurrence'):
                raise ValueError('Random row contains misleading Dense metadata')
    spec = importlib.util.spec_from_file_location('v4_auditor', Path(__file__).with_name('02_audit_modernbert_v4.py'))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    report = mod.audit(a.root)
    report.update({'positive_rows_exactly_match_dense': True, 'pair_ids_match_dense': True,
                   'query_split_matches_dense': True, 'negative_strategy': 'random_train_context_occurrence'})
    (a.root / 'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    ready = {'status': 'audited_ready_for_training', 'version': 'v4', 'control': 'Random',
             'model_tokenizer': 'ModernBERT-base', 'max_input_tokens': 2048, 'truncation': False,
             'train_pairs': 54000, 'validation_pairs': 6000, 'audit': 'audit.json', 'trained_model': False}
    (a.root / 'READY.json').write_text(json.dumps(ready, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
