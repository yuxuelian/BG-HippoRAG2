#!/usr/bin/env python3
"""Split each 2000-question sample in order into two 1000-question files."""
import argparse
import hashlib
import json
from pathlib import Path

from sample_datasets import DEFAULT_OUTPUT_DIR, DATASET_NAMES, write_jsonl


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    report = {"selection": "sequential slices [0:1000], [1000:2000]; no reshuffling", "datasets": {}}
    for dataset in DATASET_NAMES:
        source = args.input_dir / f"{dataset}.jsonl"
        with source.open(encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
        if len(rows) != 2000 or len({r['id'] for r in rows}) != 2000:
            raise ValueError(f"{dataset}: expected exactly 2000 unique IDs")
        outputs = []
        for i, folder in enumerate(("experiment_dataset", "experiment2_dataset")):
            destination = args.input_dir / folder / source.name
            part = rows[i * 1000:(i + 1) * 1000]
            write_jsonl(part, destination)
            outputs.append({"path": str(destination), "count": len(part),
                            "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()})
            print(f"wrote {len(part)} rows to {destination}")
        report["datasets"][dataset] = {"source": str(source), "count": len(rows),
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "outputs": outputs}
    (args.input_dir / "split_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
