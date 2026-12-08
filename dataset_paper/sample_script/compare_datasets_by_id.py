#!/usr/bin/env python3
"""Compare query files and official Gold sidecars by ID without changing inputs."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASETS = ("hotpotqa", "musique", "two_wiki")
MISSING = object()


def load(path):
    rows = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                row = json.loads(line)
                if not isinstance(row.get("id"), str):
                    raise ValueError(f"{path}:{number}: missing/non-string ID")
                rows.append(row)
    counts = Counter(r["id"] for r in rows)
    duplicates = {key: count for key, count in counts.items() if count > 1}
    return rows, duplicates


def compare(left_path, right_path):
    left, left_duplicates = load(left_path)
    right, right_duplicates = load(right_path)
    left_ids, right_ids = [r["id"] for r in left], [r["id"] for r in right]
    a, b = set(left_ids), set(right_ids)
    result = {
        "left_file": str(left_path), "right_file": str(right_path),
        "left_sha256": hashlib.sha256(left_path.read_bytes()).hexdigest(),
        "right_sha256": hashlib.sha256(right_path.read_bytes()).hexdigest(),
        "left_rows": len(left), "right_rows": len(right),
        "left_unique_ids": len(a), "right_unique_ids": len(b),
        "left_duplicate_ids": left_duplicates, "right_duplicate_ids": right_duplicates,
        "common_id_count": len(a & b),
        "left_only_ids": sorted(a - b), "right_only_ids": sorted(b - a),
        "same_id_set": a == b, "same_id_order": left_ids == right_ids,
        "byte_identical": left_path.read_bytes() == right_path.read_bytes(),
    }
    # Never silently collapse duplicate IDs to one arbitrary row.
    if left_duplicates or right_duplicates:
        result.update(status="duplicate_ids", same_records_by_id=False)
        return result
    by_left, by_right = {r["id"]: r for r in left}, {r["id"]: r for r in right}
    fields = sorted(set().union(*(set(r) for r in left + right)) - {"id"})
    field_counts = {key: 0 for key in fields}
    differences, identical = [], 0
    for key in left_ids:
        if key not in by_right:
            continue
        x, y = by_left[key], by_right[key]
        changed = [field for field in fields if x.get(field, MISSING) != y.get(field, MISSING)]
        if not changed:
            identical += 1
            continue
        for field in changed:
            field_counts[field] += 1
        differences.append({"id": key, "different_fields": changed,
                            "left_only_fields": sorted(set(x) - set(y)),
                            "right_only_fields": sorted(set(y) - set(x))})
    result.update(status="ok", identical_common_records=identical,
                  different_common_records=len(differences), field_difference_counts=field_counts,
                  differences=differences,
                  same_records_by_id=(a == b and not differences))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--left-dir", type=Path, default=ROOT / "dataset_paper/sample_results/experiment_dataset")
    parser.add_argument("--right-dir", type=Path, default=ROOT / "experiment/shared/00_1000_query")
    parser.add_argument("--output", type=Path, default=ROOT / "dataset_paper/sample_results/comparison_by_id.json")
    args = parser.parse_args()
    report = {"left_dir": str(args.left_dir), "right_dir": str(args.right_dir),
              "comparison": "exact parsed JSON field values by ID; no normalization; order checked separately",
              "datasets": {}}
    for dataset in DATASETS:
        results = {}
        for kind, suffix in (("queries", ".jsonl"), ("official_gold_evidence", ".official_gold_evidence.jsonl")):
            filename = dataset + suffix
            result = compare(args.left_dir / filename, args.right_dir / filename)
            results[kind] = result
            print(f"{dataset} {kind}: left={result['left_rows']}, right={result['right_rows']}, "
                  f"common={result['common_id_count']}, left_only={len(result['left_only_ids'])}, "
                  f"right_only={len(result['right_only_ids'])}, same_order={result['same_id_order']}, "
                  f"same_by_id={result['same_records_by_id']}")
            if result['status'] == 'ok':
                print(f"  identical_common={result['identical_common_records']}, "
                      f"different_common={result['different_common_records']}, "
                      f"field_differences={result['field_difference_counts']}")
        report['datasets'][dataset] = results
    report['all_same_records_by_id'] = all(r['same_records_by_id'] for d in report['datasets'].values() for r in d.values())
    paths = {(directory / (d + suffix)).resolve() for directory in (args.left_dir, args.right_dir)
             for d in DATASETS for suffix in ('.jsonl', '.official_gold_evidence.jsonl')}
    if args.output.resolve() in paths:
        raise ValueError('Report must not overwrite an input file')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Report: {args.output}")


if __name__ == '__main__':
    main()
