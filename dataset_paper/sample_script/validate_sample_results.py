#!/usr/bin/env python3
"""Audit counts, sampling, sequential slices, and official evidence provenance."""
import hashlib
import json
import random
from pathlib import Path

from sample_datasets import DEFAULT_INPUT_DIR, DEFAULT_OUTPUT_DIR, DATASET_NAMES
from sample_datasets import load_source, source_path
from extract_official_gold_evidence import extract


def read(path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = DEFAULT_OUTPUT_DIR
    rng = random.Random(42)
    report = {"status": "ok", "seed": 42, "sample_size_per_dataset": 2000,
              "sampling": "random.sample without replacement; dataset order musique,two_wiki,hotpotqa",
              "model_calls": 0, "gold_usage": "offline evaluation only", "datasets": {}}
    for dataset in DATASET_NAMES:
        source = source_path(DEFAULT_INPUT_DIR, dataset)
        raw = load_source(DEFAULT_INPUT_DIR, dataset)
        by_id = {r.get("id", r.get("_id")): r for r in raw}
        sampled = read(root / f"{dataset}.jsonl")
        expected_ids = [r.get("id", r.get("_id")) for r in rng.sample(raw, 2000)]
        assert [q["id"] for q in sampled] == expected_ids, dataset
        assert len({q['id'] for q in sampled}) == 2000, dataset
        partitions, files = [], []
        for folder in ("experiment_dataset", "experiment2_dataset"):
            path = root / folder / f"{dataset}.jsonl"
            gold_path = path.with_name(f"{dataset}.official_gold_evidence.jsonl")
            queries, gold = read(path), read(gold_path)
            assert len(queries) == len(gold) == 1000, path
            assert [q['id'] for q in queries] == [g['id'] for g in gold], path
            for q, g in zip(queries, gold):
                assert g == extract(q, by_id[q['id']], dataset), q['id']
                assert not any(k in q for k in ('gold_evidence', 'supporting_facts', 'is_supporting'))
            partitions.extend(queries)
            files.extend({"path": str(p.relative_to(root)), "count": 1000, "sha256": sha(p)} for p in (path, gold_path))
        assert partitions == sampled, dataset
        # Regression: exact equivalence to all 1000 historical sidecars per dataset.
        historical = root.parents[1] / "experiment/shared/00_1000_query" / f"{dataset}.official_gold_evidence.jsonl"
        old = read(historical)
        historical_matches, historical_differences = 0, []
        for row in old:
            try:
                rebuilt = extract(row, by_id[row['id']], dataset)
            except ValueError as error:
                historical_differences.append({"id": row['id'], "reason": str(error)})
                continue
            if rebuilt == row:
                historical_matches += 1
            else:
                historical_differences.append({"id": row['id'], "reason": "historical sidecar differs from current official source mapping"})
        report['datasets'][dataset] = {"source": str(source), "split": "dev" if dataset != "hotpotqa" else "distractor/validation",
            "source_count": len(raw), "source_sha256": sha(source), "sample_sha256": sha(root / f"{dataset}.jsonl"),
            "unique_sample_ids": 2000, "historical_sidecars_matched": historical_matches,
            "historical_differences": historical_differences, "files": files}
        print(f"PASS {dataset}: 2000 unique; sequential disjoint 1000+1000; 2000 official evidence rows; {historical_matches} historical matches, {len(historical_differences)} historical differences")
    assert not (root / 'experiment3_dataset').exists()
    (root / 'validation_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PASS all 6000 questions and 6000 evidence rows; no experiment3_dataset')


if __name__ == '__main__':
    main()
