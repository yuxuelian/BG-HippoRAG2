#!/usr/bin/env python3
"""Sample dev/validation datasets without replacement, preserving sampled order."""

import argparse
import json
import random
import tempfile
from pathlib import Path
from typing import Any, Iterable

import pandas as pd


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT_DIR = Path.home() / "original_dataset"
DEFAULT_OUTPUT_DIR = REPOSITORY_ROOT / "dataset_paper/sample_results"
DATASET_NAMES = ("musique", "two_wiki", "hotpotqa")


def source_path(input_dir: Path, dataset: str) -> Path:
    candidates = {
        "musique": ["musique/musique_ans_v1.0_dev.jsonl", "MuSiQue/musique_ans_v1.0_dev.jsonl"],
        "two_wiki": ["2wikimultihopqa/dev.json", "2WikiMultihopQA/dev.parquet"],
        "hotpotqa": ["hotpot_qa/distractor/validation-00000-of-00001.parquet"],
    }[dataset]
    for relative in candidates:
        path = input_dir / relative
        if path.is_file():
            return path
    raise FileNotFoundError(f"Missing {dataset} source under {input_dir}: {candidates}")


def load_source(input_dir: Path, dataset: str) -> list[dict[str, Any]]:
    path = source_path(input_dir, dataset)
    if path.suffix == ".parquet":
        return pd.read_parquet(path).to_dict("records")
    with path.open(encoding="utf-8") as handle:
        if path.suffix == ".json":
            return json.load(handle)
        return [json.loads(line) for line in handle if line.strip()]


def to_list(value: Any) -> list[Any]:
    """Convert pandas/NumPy container values to ordinary Python lists."""
    return value.tolist() if hasattr(value, "tolist") else list(value)


def join_sentences(sentences: Iterable[Any]) -> str:
    return " ".join(str(sentence).strip() for sentence in sentences if str(sentence).strip())


def sample_rows(rows: list[dict[str, Any]], count: int, rng: random.Random) -> list[dict[str, Any]]:
    if len(rows) < count:
        raise ValueError(f"dataset contains only {len(rows)} rows; cannot sample {count}")
    return rng.sample(rows, count)


def load_musique(input_dir: Path) -> list[dict[str, Any]]:
    # MuSiQue publishes the evaluation/test split under the ``dev`` filename.
    records = []
    for row in load_source(input_dir, "musique"):
        records.append(
            {
                "id": row["id"],
                "dataset": "musique",
                "question": row["question"],
                "answers": [row["answer"], *row.get("answer_aliases", [])],
                "contexts": [
                    {"title": paragraph["title"], "text": paragraph["paragraph_text"]}
                    for paragraph in row["paragraphs"]
                ],
            }
        )
    return records


def load_two_wiki(input_dir: Path) -> list[dict[str, Any]]:
    records = []
    for row in load_source(input_dir, "two_wiki"):
        context = row["context"]
        if isinstance(context, str):
            context = json.loads(context)
        records.append(
            {
                "id": row["_id"],
                "dataset": "two_wiki",
                "question": row["question"],
                "answers": [row["answer"]],
                "contexts": [
                    {"title": title, "text": join_sentences(sentences)}
                    for title, sentences in context
                ],
            }
        )
    return records


def load_hotpotqa(input_dir: Path) -> list[dict[str, Any]]:
    # Use the distractor setting so each question retains its candidate passages.
    records = []
    for row in load_source(input_dir, "hotpotqa"):
        context = row["context"]
        records.append(
            {
                "id": row["id"],
                "dataset": "hotpotqa",
                "question": row["question"],
                "answers": [row["answer"]],
                "contexts": [
                    {"title": title, "text": join_sentences(sentences)}
                    for title, sentences in zip(
                        to_list(context["title"]), to_list(context["sentences"])
                    )
                ],
            }
        )
    return records


def write_jsonl(records: list[dict[str, Any]], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=destination.parent, delete=False
    ) as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        temporary_path = Path(handle.name)
    temporary_path.replace(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--sample-size", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.sample_size <= 0:
        parser.error("--sample-size must be positive")
    rng = random.Random(args.seed)
    datasets = {
        "musique.jsonl": load_musique(args.input_dir),
        "two_wiki.jsonl": load_two_wiki(args.input_dir),
        "hotpotqa.jsonl": load_hotpotqa(args.input_dir),
    }
    for filename, records in datasets.items():
        sampled = sample_rows(records, args.sample_size, rng)
        destination = args.output_dir / filename
        write_jsonl(sampled, destination)
        print(f"wrote {len(sampled)} rows to {destination}")


if __name__ == "__main__":
    main()
