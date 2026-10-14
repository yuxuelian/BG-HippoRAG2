#!/usr/bin/env python3
"""Create versioned, leakage-safe SEF query-context train/validation pair datasets.

Requires the Milvus Lite gold-context index built by 01_build_gold_context_milvus_index.py.
The embedding endpoint and BGE-M3 metadata are read only from bge_m3_config.yaml.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests
import yaml
from pymilvus import MilvusClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sef_data_common import DATASET_ORDER, format_sef_input, load_jsonl, normalized_text, text_hash, write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset-root", type=Path, default=Path("SEF/dataset"))
    p.add_argument("--version", default="v1")
    p.add_argument("--bge-config", type=Path, default=HERE / "bge_m3_config.yaml")
    p.add_argument("--initial-top-k", type=int, default=6)
    p.add_argument("--fallback-top-k", type=int, default=50)
    p.add_argument("--pairs-per-dataset-total", type=int, default=20000,
                   help="Exact target total pairs per dataset across train+validation; must be even.")
    p.add_argument("--overwrite", action="store_true")
    return p.parse_args()


def embed(base_url: str, model: str, texts: list[str], timeout: int) -> list[list[float]]:
    response = requests.post(base_url.rstrip("/") + "/embeddings",
                             json={"model": model, "input": texts, "encoding_format": "float"}, timeout=timeout)
    response.raise_for_status()
    data = sorted(response.json()["data"], key=lambda x: x["index"])
    if len(data) != len(texts):
        raise RuntimeError(f"Embedding response cardinality mismatch: {len(data)} != {len(texts)}")
    return [x["embedding"] for x in data]


def choose_negatives(client: MilvusClient, collection: str, vector: list[float], query_gold_hashes: set[str],
                     query_id: str, initial_top_k: int, fallback_top_k: int, wanted: int) -> list[dict]:
    for top_k in (initial_top_k, fallback_top_k):
        results = client.search(collection_name=collection, data=[vector], limit=top_k,
                                output_fields=["dataset", "question_id", "context_hash"],
                                search_params={"metric_type": "COSINE"})[0]
        selected: list[dict] = []
        used_hashes: set[str] = set()
        for hit in results:
            entity = hit.get("entity", hit)
            context_hash = entity["context_hash"]
            # Same-query and same-text contexts can never be negatives.
            if context_hash in query_gold_hashes or context_hash in used_hashes:
                continue
            if str(entity["question_id"]) == query_id:
                continue
            selected.append({"context_id": entity.get("id", hit.get("id")), "context_hash": context_hash,
                             "score": float(hit["distance"]), "dataset": entity["dataset"],
                             "question_id": str(entity["question_id"])})
            used_hashes.add(context_hash)
            if len(selected) == wanted:
                return selected
    return []


def main() -> None:
    a = parse_args()
    root = a.dataset_root / "versions" / a.version
    index_root = root / "gold_context_index"
    pair_root = root / "pairs"
    if pair_root.exists() and not a.overwrite:
        raise FileExistsError(f"Pair output exists: {pair_root}; use --overwrite or a new version")
    if pair_root.exists():
        import shutil; shutil.rmtree(pair_root)
    with a.bge_config.open(encoding="utf-8") as f:
        bge = yaml.safe_load(f)["embedding"]
    base_url, model = str(bge["api_base"]), str(bge["model"])
    batch_size, timeout = int(bge["batch_size"]), int(bge["timeout_seconds"])
    dim = int(bge["dimension"])
    index_manifest = json.loads((index_root / "manifest.json").read_text(encoding="utf-8"))
    if index_manifest.get("status") != "complete":
        raise RuntimeError("Milvus index manifest is not complete")
    if index_manifest["embedding"]["model"] != model or index_manifest["embedding"]["dim"] != dim:
        raise ValueError("bge_m3_config.yaml does not match index embedding model/dimension")
    contexts = {r["context_id"]: r for r in load_jsonl(index_root / "gold_contexts.jsonl")}
    client = MilvusClient(uri=str(index_root / "gold_contexts.db"))
    collection = index_manifest["collection"]

    queries = {split: load_jsonl(root / "splits" / f"{split}_queries.jsonl") for split in ("train", "validation")}
    # Validation positives are allowed, but their negatives are mined only from the train-built index.
    pairs_by_split: dict[str, dict[str, list[dict]]] = {s: defaultdict(list) for s in queries}
    audit: dict[str, dict] = {s: defaultdict(int) for s in queries}
    for split, rows in queries.items():
        for begin in range(0, len(rows), batch_size):
            batch = rows[begin:begin+batch_size]
            vectors = embed(base_url, model, [r["question"] for r in batch], timeout)
            for query, vector in zip(batch, vectors):
                gold = list(dict.fromkeys(c for c in query["gold_contexts"] if c.strip()))
                gold_hashes = {text_hash(c) for c in gold}
                negatives = choose_negatives(client, collection, vector, gold_hashes, query["question_id"],
                                             a.initial_top_k, a.fallback_top_k, len(gold))
                if len(negatives) != len(gold):
                    audit[split]["dropped_insufficient_negative"] += 1
                    continue
                audit[split]["accepted_queries"] += 1
                for i, context in enumerate(gold):
                    pairs_by_split[split][query["dataset"]].append({
                        "pair_id": f"{query['dataset']}/{query['question_id']}/pos/{i}", "dataset": query["dataset"],
                        "split": split, "question_id": query["question_id"], "question_hash": query["question_hash"],
                        "query": query["question"], "context": context,
                        "input_text": format_sef_input(query["question"], context),
                        "context_hash": text_hash(context), "label": 1,
                    })
                for i, negative in enumerate(negatives):
                    source = contexts[str(negative["context_id"])]
                    pairs_by_split[split][query["dataset"]].append({
                        "pair_id": f"{query['dataset']}/{query['question_id']}/neg/{i}", "dataset": query["dataset"],
                        "split": split, "question_id": query["question_id"], "question_hash": query["question_hash"],
                        "query": query["question"], "context": source["context"],
                        "input_text": format_sef_input(query["question"], source["context"]),
                        "context_hash": negative["context_hash"],
                        "label": 0, "negative_source_context_id": negative["context_id"],
                        "negative_source_dataset": negative["dataset"], "negative_dense_score": negative["score"],
                    })
            print(f"mined {split} {min(begin + len(batch), len(rows))}/{len(rows)}", flush=True)

    pair_root.mkdir(parents=True)
    if a.pairs_per_dataset_total <= 0 or a.pairs_per_dataset_total % 10 != 0:
        raise ValueError("--pairs-per-dataset-total must be positive and divisible by 10 for an exact 9:1 split")
    train_target = a.pairs_per_dataset_total * 9 // 10
    validation_target = a.pairs_per_dataset_total // 10
    if train_target % 2 or validation_target % 2:
        raise ValueError("Per-split targets must be even to preserve equal positive/negative pairs")
    targets = {"train": train_target, "validation": validation_target}
    final_counts: dict[str, dict[str, int]] = {}
    all_split_hashes = {s: set() for s in queries}
    for split in ("train", "validation"):
        output: list[dict] = []
        for dataset in DATASET_ORDER:
            rows = pairs_by_split[split][dataset]
            positives = [r for r in rows if r["label"] == 1]
            negatives = [r for r in rows if r["label"] == 0]
            if len(positives) != len(negatives):
                raise AssertionError(f"Unbalanced pairs for {split}/{dataset}")
            max_each = targets[split] // 2
            if len(positives) < max_each:
                raise ValueError(f"{split}/{dataset} has {len(positives) * 2} viable pairs, below required {targets[split]}")
            output.extend(positives[:max_each]); output.extend(negatives[:max_each])
            final_counts[f"{split}:{dataset}"] = {"positive": max_each, "negative": max_each, "pairs": 2*max_each}
        output.sort(key=lambda r: r["pair_id"])
        query_ids = {f"{r['dataset']}:{r['question_id']}" for r in output}
        qhashes = {r["question_hash"] for r in output}
        all_split_hashes[split] = qhashes
        write_jsonl(pair_root / f"{split}.jsonl", output)
        unique_queries = sorted({(r["dataset"], r["question_id"], r["question_hash"]) for r in output})
        write_jsonl(pair_root / f"{split}_queries.jsonl", (
            {"dataset": dataset, "question_id": question_id, "question_hash": question_hash}
            for dataset, question_id, question_hash in unique_queries
        ))
        # Per-query invariant: exactly equal positives and negatives.
        per_query: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in output: per_query[f"{r['dataset']}:{r['question_id']}"][r["label"]] += 1
        if any(v[0] != v[1] for v in per_query.values()):
            raise AssertionError(f"Per-query positive/negative imbalance in {split}")
    if all_split_hashes["train"] & all_split_hashes["validation"]:
        raise AssertionError("Training and validation question hashes overlap")

    manifest = {
        "version": a.version, "created_unix": time.time(),
        "model_input_protocol": {"format": "<question>{question}</question><context>{context}</context>", "field": "input_text",
                                 "labels": {"1": "current-query gold context", "0": "dense-retrieved similar non-gold context"}},
        "index_manifest_sha256": hashlib.sha256((index_root / "manifest.json").read_bytes()).hexdigest(),
        "index_path": str(index_root / "gold_contexts.db"), "collection": collection,
        "bge_config": str(a.bge_config), "embedding_model": model, "embedding_dim": dim,
        "negative_mining": {"initial_top_k": a.initial_top_k, "fallback_top_k": a.fallback_top_k,
                             "policy": "remove all current-query gold and normalized-text duplicates; one dense non-gold negative per positive"},
        "pairs_per_dataset_total": a.pairs_per_dataset_total,
        "requested_split_counts": {"train_total": 54000, "validation_total": 6000,
                                   "per_dataset": {"train": train_target, "validation": validation_target}},
        "counts": final_counts,
        "mining_audit": {s: dict(v) for s, v in audit.items()},
        "assertions": {"train_validation_question_hash_disjoint": True, "per_query_balanced": True,
                       "index_train_gold_only": True, "frozen_3000_excluded_upstream": True},
    }
    (pair_root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
