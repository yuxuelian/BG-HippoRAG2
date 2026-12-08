#!/usr/bin/env python3
"""Extract context passages from the sample JSONL datasets into text corpora."""

import argparse
import json
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT_DIR = REPOSITORY_ROOT / "dataset_paper/sample_results"
DEFAULT_OUTPUT_DIR = DEFAULT_INPUT_DIR
DATASET_NAMES = ("hotpotqa", "musique", "two_wiki")


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def format_record(record: dict) -> str:
    return "\n".join(
        f"{context['title']}: {context['text']}" for context in record["contexts"]
    )


def write_corpus(records: list[dict], destination: Path) -> None:
    corpus = "\n\n".join(format_record(record) for record in records)
    destination.write_text(corpus + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for dataset_name in DATASET_NAMES:
        source = args.input_dir / f"{dataset_name}.jsonl"
        destination = args.output_dir / f"{dataset_name}.txt"
        records = read_jsonl(source)
        write_corpus(records, destination)
        print(f"wrote {len(records)} records to {destination}")


if __name__ == "__main__":
    main()
