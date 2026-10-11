"""Shared, deterministic data utilities for SEF training-data preparation.

This module never loads model weights. Embeddings are requested from an already-running
OpenAI-compatible endpoint so the builders obey the project model-service lifecycle.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable

import pyarrow.parquet as pq

DATASET_ORDER = ("hotpotqa", "two_wiki", "musique")


def normalized_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(value.split())


def text_hash(value: str) -> str:
    return hashlib.sha256(normalized_text(value).encode("utf-8")).hexdigest()


def stable_int(value: str, seed: int) -> int:
    return int(hashlib.sha256(f"{seed}:{value}".encode("utf-8")).hexdigest()[:16], 16)


def format_sef_input(question: str, context: str) -> str:
    """Immutable SEF classifier input protocol used for both training and inference."""
    return f"<question>{question}</question><context>{context}</context>"


def has_answer_leakage(question: str) -> bool:
    """Reject source questions that embed an answer, e.g. ``...? A: Yamaha``.

    A terminal question mark is deliberately not required: several official HotpotQA
    and MuSiQue questions are grammatical interrogatives without one.
    """
    return bool(re.search(r"(?:^|\s)(?:a|answer)\s*:\s*\S", question or "", flags=re.IGNORECASE))


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            n += 1
    return n


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def holdout_records(holdout_root: Path) -> dict[str, set[str]]:
    """Return dataset-qualified IDs and question hashes from frozen 3,000-query files."""
    aliases = {"hotpotqa": "hotpotqa", "two_wiki": "two_wiki", "musique": "musique"}
    ids: set[str] = set()
    hashes: set[str] = set()
    counts: dict[str, int] = {}
    for file_dataset, normalized_dataset in aliases.items():
        path = holdout_root / f"{file_dataset}.jsonl"
        if not path.exists():
            raise FileNotFoundError(f"Missing frozen holdout file: {path}")
        rows = load_jsonl(path)
        counts[normalized_dataset] = len(rows)
        for row in rows:
            ids.add(f"{normalized_dataset}:{row['id']}")
            hashes.add(text_hash(row["question"]))
    if sum(counts.values()) != 3000 or any(v != 1000 for v in counts.values()):
        raise ValueError(f"Expected exactly 3 x 1000 frozen questions, found {counts}")
    return {"ids": ids, "hashes": hashes, "counts": counts}


def _join_context(title: str, sentences: list[str]) -> str:
    text = " ".join(str(x).strip() for x in sentences if str(x).strip())
    return f"{title}\n{text}" if title else text


def iter_hotpotqa(root: Path) -> Iterable[dict[str, Any]]:
    paths = sorted((root / "hotpot_qa" / "fullwiki").glob("train-*.parquet"))
    if not paths:
        raise FileNotFoundError("No HotpotQA fullwiki train parquet files found")
    for path in paths:
        for row in pq.read_table(path).to_pylist():
            contexts = row["context"]
            titles = list(contexts["title"])
            sentences = list(contexts["sentences"])
            passages = [_join_context(t, s) for t, s in zip(titles, sentences)]
            supporting = row.get("supporting_facts") or {}
            support_titles = set(supporting.get("title", []))
            gold = [p for t, p in zip(titles, passages) if t in support_titles and p.strip()]
            yield {
                "dataset": "hotpotqa", "question_id": str(row["id"]), "question": row["question"],
                "answer_aliases": [str(row['answer'])],
                "gold_contexts": list(dict.fromkeys(gold)),
            }


def iter_two_wiki(root: Path) -> Iterable[dict[str, Any]]:
    path = root / "2wikimultihopqa" / "train.json"
    with path.open(encoding="utf-8") as f:
        rows = json.load(f)
    for row in rows:
        contexts = row.get("context") or []
        by_title = {str(title): _join_context(str(title), list(sentences)) for title, sentences in contexts}
        support_titles = {str(pair[0]) for pair in row.get("supporting_facts", [])}
        gold = [by_title[t] for t in support_titles if t in by_title and by_title[t].strip()]
        yield {
            "dataset": "two_wiki", "question_id": str(row["_id"]), "question": row["question"],
            "answer_aliases": [str(row['answer'])],
            "gold_contexts": list(dict.fromkeys(gold)),
        }


def iter_musique(root: Path) -> Iterable[dict[str, Any]]:
    path = root / "musique" / "musique_full_v1.0_train.jsonl"
    with path.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            # MuSiQue full contains answerable and deliberately unanswerable variants
            # of the SAME question ID. Only answerable records define complete gold.
            if row.get('answerable') is not True:
                continue
            gold = []
            for p in row.get("paragraphs", []):
                if p.get("is_supporting"):
                    text = _join_context(str(p.get("title", "")), [str(p.get("paragraph_text", ""))])
                    if text.strip():
                        gold.append(text)
            yield {
                "dataset": "musique", "question_id": str(row["id"]), "question": row["question"],
                "answer_aliases": list(dict.fromkeys([str(row['answer'])] + list(row.get('answer_aliases') or []))),
                "gold_contexts": list(dict.fromkeys(gold)),
            }


def iter_records(raw_root: Path, dataset: str) -> Iterable[dict[str, Any]]:
    if dataset == "hotpotqa":
        return iter_hotpotqa(raw_root)
    if dataset == "two_wiki":
        return iter_two_wiki(raw_root)
    if dataset == "musique":
        return iter_musique(raw_root)
    raise ValueError(f"Unsupported dataset: {dataset}")
