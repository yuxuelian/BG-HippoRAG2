#!/usr/bin/env python3
"""Build the leakage-safe SEF gold-context Milvus Lite index.

The index contains only gold contexts from query-level TRAIN splits.  It excludes
all 3,000 frozen end-to-end questions before sampling, and never loads BGE-M3
locally: embeddings come from a configured OpenAI-compatible embedding service.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import requests
import yaml
from pymilvus import DataType, MilvusClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sef_data_common import DATASET_ORDER, has_answer_leakage, holdout_records, iter_records, normalized_text, stable_int, text_hash, write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--raw-root", type=Path, default=Path("/home/kaibo/ba-rag-paper/original_dataset"))
    p.add_argument("--holdout-root", type=Path, default=Path("experiment/shared/00_1000_query"))
    p.add_argument("--output-root", type=Path, default=Path("SEF/dataset"))
    p.add_argument("--version", default="v1")
    p.add_argument("--bge-config", type=Path, default=HERE / "bge_m3_config.yaml",
                   help="BGE-M3 embedding service configuration YAML.")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-queries-per-dataset", type=int, default=20000,
                   help="Maximum eligible questions per dataset before 9:1 split; 0 means all.")
    p.add_argument("--target-index-contexts", type=int, default=100000,
                   help="Total context count, sampled evenly by dataset; 0 means all training gold contexts.")
    p.add_argument("--overwrite", action="store_true")
    return p.parse_args()


def atomic_json(path: Path, payload: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def embed(base_url: str, model: str, texts: list[str], timeout: int) -> list[list[float]]:
    url = base_url.rstrip("/") + "/embeddings"
    response = requests.post(url, json={"model": model, "input": texts, "encoding_format": "float"}, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    data = sorted(payload["data"], key=lambda x: x["index"])
    if len(data) != len(texts):
        raise RuntimeError(f"Embedding endpoint returned {len(data)} vectors for {len(texts)} inputs")
    return [x["embedding"] for x in data]


def main() -> None:
    a = parse_args()
    with a.bge_config.open(encoding="utf-8") as f:
        bge = yaml.safe_load(f)["embedding"]
    embedding_base_url = str(bge["api_base"])
    embedding_model = str(bge["model"])
    embedding_dim = int(bge["dimension"])
    embedding_batch_size = int(bge["batch_size"])
    timeout = int(bge["timeout_seconds"])
    version_root = a.output_root / "versions" / a.version
    index_root = version_root / "gold_context_index"
    split_root = version_root / "splits"
    db_path = index_root / "gold_contexts.db"
    checkpoint_path = index_root / "build_checkpoint.json"
    resume = version_root.exists() and checkpoint_path.exists() and not a.overwrite
    if version_root.exists() and not resume:
        if not a.overwrite:
            raise FileExistsError(f"Version exists: {version_root}; choose --version or pass --overwrite")
        shutil.rmtree(version_root)
    index_root.mkdir(parents=True)

    holdout = holdout_records(a.holdout_root)
    selected: dict[str, list[dict]] = {}
    audit: dict[str, dict] = {}
    question_hash_owner: dict[str, str] = {}
    for dataset in DATASET_ORDER:
        eligible, removed_id, removed_hash, removed_empty, duplicate_question, removed_answer_leakage = [], 0, 0, 0, 0, 0
        seen_dataset_ids: set[str] = set()
        seen_dataset_hashes: set[str] = set()
        for record in iter_records(a.raw_root, dataset):
            qid_key = f"{dataset}:{record['question_id']}"
            qhash = text_hash(record["question"])
            if has_answer_leakage(record["question"]):
                removed_answer_leakage += 1; continue
            if qid_key in holdout["ids"]:
                removed_id += 1; continue
            if record["question_id"] in seen_dataset_ids or qhash in seen_dataset_hashes:
                duplicate_question += 1; continue
            # Only cross-dataset duplicate questions are excluded. Same-dataset duplicates are
            # handled above and must not silently erase unique MuSiQue examples.
            if qhash in holdout["hashes"] or (qhash in question_hash_owner and question_hash_owner[qhash] != dataset):
                removed_hash += 1; continue
            if not record["gold_contexts"]:
                removed_empty += 1; continue
            seen_dataset_ids.add(record["question_id"])
            seen_dataset_hashes.add(qhash)
            question_hash_owner[qhash] = dataset
            eligible.append({**record, "question_hash": qhash})
        eligible.sort(key=lambda r: stable_int(r["question_id"], a.seed))
        if a.max_queries_per_dataset:
            eligible = eligible[:a.max_queries_per_dataset]
        # deterministic query-level 9:1; enforce at least one validation query when possible
        n_dev = max(1, round(len(eligible) * 0.1)) if len(eligible) > 1 else 0
        dev_ids = {r["question_id"] for r in eligible[-n_dev:]} if n_dev else set()
        for r in eligible:
            r["split"] = "validation" if r["question_id"] in dev_ids else "train"
        selected[dataset] = eligible
        audit[dataset] = {"eligible_after_holdout": len(eligible), "removed_by_id": removed_id,
                          "removed_by_question_hash": removed_hash, "duplicate_within_dataset": duplicate_question,
                          "removed_answer_leakage": removed_answer_leakage, "removed_empty_gold": removed_empty,
                          "train_queries": len(eligible)-len(dev_ids), "validation_queries": len(dev_ids)}

    # Split manifests are source data for the pair builder and its leakage assertions.
    # Do not rewrite them during a resume: their existing bytes are part of the run provenance.
    if not resume:
        for split in ("train", "validation"):
            write_jsonl(split_root / f"{split}_queries.jsonl", (r for ds in DATASET_ORDER for r in selected[ds] if r["split"] == split))

    by_dataset: dict[str, list[dict]] = defaultdict(list)
    for dataset in DATASET_ORDER:
        for q in selected[dataset]:
            if q["split"] != "train": continue
            # Gold-context occurrences from distinct source queries remain distinct index records.
            # This preserves the requested balanced 100k pool even when MuSiQue reuses context text.
            # Duplicate text is excluded later when mining negatives for the current query.
            query_seen_context_hashes: set[str] = set()
            for ordinal, context in enumerate(q["gold_contexts"]):
                chash = text_hash(context)
                if chash in query_seen_context_hashes:
                    continue
                query_seen_context_hashes.add(chash)
                by_dataset[dataset].append({
                    "context_id": f"{dataset}/{q['question_id']}/{ordinal}", "dataset": dataset,
                    "question_id": q["question_id"], "question_hash": q["question_hash"],
                    "context": context, "context_hash": chash, "split": "train",
                })
    if a.target_index_contexts:
        quota = a.target_index_contexts // len(DATASET_ORDER)
        remainder = a.target_index_contexts % len(DATASET_ORDER)
        for i, dataset in enumerate(DATASET_ORDER):
            by_dataset[dataset].sort(key=lambda r: stable_int(r["context_id"], a.seed))
            requested = quota + (1 if i < remainder else 0)
            if len(by_dataset[dataset]) < requested:
                raise ValueError(f"{dataset} provides only {len(by_dataset[dataset])} unique train gold contexts, "
                                 f"below the balanced quota {requested}; refusing an imbalanced index")
            by_dataset[dataset] = by_dataset[dataset][:requested]
    contexts = [r for dataset in DATASET_ORDER for r in by_dataset[dataset]]
    if not contexts:
        raise ValueError("No gold contexts selected for index")

    context_manifest_sha256 = hashlib.sha256("\n".join(r["context_id"] for r in contexts).encode()).hexdigest()
    if resume:
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if checkpoint["context_manifest_sha256"] != context_manifest_sha256 or checkpoint["total_contexts"] != len(contexts):
            raise RuntimeError("Resume checkpoint does not match the deterministic context manifest")
        completed = int(checkpoint["completed_contexts"])
    else:
        write_jsonl(index_root / "gold_contexts.jsonl", contexts)
        completed = 0
    manifest = {
        "version": a.version, "created_unix": time.time(), "raw_root": str(a.raw_root),
        "holdout_root": str(a.holdout_root), "holdout_counts": holdout["counts"],
        "seed": a.seed, "max_queries_per_dataset": a.max_queries_per_dataset,
        "target_index_contexts": a.target_index_contexts, "actual_index_contexts": len(contexts),
        "context_counts_by_dataset": {d: len(by_dataset[d]) for d in DATASET_ORDER},
        "query_audit": audit, "embedding": {"base_url": embedding_base_url, "model": embedding_model,
        "dim": embedding_dim, "batch_size": embedding_batch_size,
        "config_path": str(a.bge_config), "normalized": bool(bge.get("normalized", True))},
        "holdout_question_hash_sha256": hashlib.sha256("\n".join(sorted(holdout["hashes"])).encode()).hexdigest(),
        "context_manifest_sha256": context_manifest_sha256, "status": "building", "completed_contexts": completed,
    }
    atomic_json(index_root / "manifest.json", manifest)

    client = MilvusClient(uri=str(db_path))
    collection = "sef_gold_contexts"
    if not resume:
        schema = client.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=256)
        schema.add_field("dataset", DataType.VARCHAR, max_length=32)
        schema.add_field("question_id", DataType.VARCHAR, max_length=128)
        schema.add_field("context_hash", DataType.VARCHAR, max_length=64)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=embedding_dim)
        client.create_collection(collection_name=collection, schema=schema)
        index_params = client.prepare_index_params()
        index_params.add_index(field_name="vector", index_type="FLAT", metric_type="COSINE")
        client.create_index(collection_name=collection, index_params=index_params)
        atomic_json(checkpoint_path, {"version": a.version, "total_contexts": len(contexts),
                                      "completed_contexts": 0, "context_manifest_sha256": context_manifest_sha256,
                                      "embedding_batch_size": embedding_batch_size, "status": "building"})

    for start in range(completed, len(contexts), embedding_batch_size):
        batch = contexts[start:start+embedding_batch_size]
        vectors = embed(embedding_base_url, embedding_model, [r["context"] for r in batch], timeout)
        if any(len(v) != embedding_dim for v in vectors):
            raise ValueError(f"Unexpected vector dimension in batch {start}")
        client.insert(collection_name=collection, data=[
            {"id": r["context_id"], "dataset": r["dataset"], "question_id": r["question_id"],
             "context_hash": r["context_hash"], "vector": v} for r, v in zip(batch, vectors)
        ])
        # Durability boundary: no later batch is requested before this batch is flushed and checkpointed.
        client.flush(collection_name=collection)
        completed = start + len(batch)
        atomic_json(checkpoint_path, {"version": a.version, "total_contexts": len(contexts),
                                      "completed_contexts": completed, "context_manifest_sha256": context_manifest_sha256,
                                      "embedding_batch_size": embedding_batch_size, "status": "building"})
        manifest["completed_contexts"] = completed
        atomic_json(index_root / "manifest.json", manifest)
        print(f"indexed+flushed {completed}/{len(contexts)}", flush=True)
    manifest.update({"status": "complete", "milvus_lite_db": str(db_path), "collection": collection,
                     "collection_rows": len(contexts), "completed_contexts": len(contexts)})
    atomic_json(index_root / "manifest.json", manifest)
    atomic_json(checkpoint_path, {"version": a.version, "total_contexts": len(contexts),
                                  "completed_contexts": len(contexts), "context_manifest_sha256": context_manifest_sha256,
                                  "embedding_batch_size": embedding_batch_size, "status": "complete"})
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
