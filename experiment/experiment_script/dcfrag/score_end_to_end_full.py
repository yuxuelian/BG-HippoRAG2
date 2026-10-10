#!/usr/bin/env python3
"""Offline Gold-after-runtime scorer for the end-to-end graph+dense QA runner.

Reads only completed per-query JSON artifacts and official Gold files. It never
calls a model and never changes runtime artifacts. Outputs dataset-level
``offline-metrics.json`` and per-query ``per-query-metrics.jsonl``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from pathlib import Path
from typing import Any

import numpy as np
from hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score

ROOT = Path(__file__).resolve().parents[3]
DATASETS = ("hotpotqa", "musique", "two_wiki")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def passage_key(title: str, text: str) -> str:
    return "chunk-" + hashlib.md5(f"{title}\n{text}".encode("utf-8")).hexdigest()


def gold_evidence(dataset: str) -> dict[str, set[str]]:
    path = ROOT / "experiment/shared/00_1000_query" / f"{dataset}.official_gold_evidence.jsonl"
    result: dict[str, set[str]] = {}
    for row in rows(path):
        evidence_block = row.get("gold_evidence") or row.get("official_evidence") or {}
        evidence = evidence_block.get("evidence") or []
        result[row["id"]] = {passage_key(x["title"], x["text"]) for x in evidence}
    return result


def answers(dataset: str) -> dict[str, list[str]]:
    path = ROOT / "experiment/shared/00_1000_query" / f"{dataset}.jsonl"
    return {row["id"]: row.get("answers") or [] for row in rows(path)}


def evidence_metrics(selected: list[str], gold: set[str]) -> dict[str, float | int]:
    selected_set = set(selected)
    hits = len(selected_set & gold)
    recall = hits / len(gold) if gold else 0.0
    precision = hits / len(selected_set) if selected_set else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "cer": int(bool(gold) and gold.issubset(selected_set)),
        "evidence_recall": recall,
        "evidence_precision": precision,
        "supporting_evidence_f1": f1,
        "gold_evidence_count": len(gold),
        "selected_unique_count": len(selected_set),
        "gold_hits": hits,
    }


def mean(values: list[float | int]) -> float:
    return float(np.mean(np.asarray(values, dtype=float))) if values else 0.0


def percentile(values: list[float], p: float) -> float | None:
    return float(np.percentile(np.asarray(values, dtype=float), p)) if values else None


def safe_number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and math.isfinite(float(value)) else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=DATASETS, required=True)
    parser.add_argument("--run-dir", type=Path, required=True, help="One dataset output directory containing results/ and failed/")
    parser.add_argument("--output", type=Path, default=None, help="Summary JSON; defaults to <run-dir>/offline-metrics.json")
    parser.add_argument("--per-query-output", type=Path, default=None, help="Per-query JSONL; defaults to <run-dir>/per-query-metrics.jsonl")
    parser.add_argument("--allow-incomplete", action="store_true", help="Score completed rows even if the full runtime is not closed")
    parser.add_argument("--query-id", default=None, help="Score only one completed query ID")
    parser.add_argument("--write-back", action="store_true", help="Write this run's per-query offline metrics into each source result JSON")
    args = parser.parse_args()

    run_dir = args.run_dir.resolve()
    result_dir = run_dir / "results"
    failed_dir = run_dir / "failed"
    output = (args.output or run_dir / "offline-metrics.json").resolve()
    per_query_output = (args.per_query_output or run_dir / "per-query-metrics.jsonl").resolve()
    if not result_dir.is_dir():
        raise SystemExit(f"missing result directory: {result_dir}")

    result_files = sorted(result_dir.glob("*.json"))
    runtime = []
    for path in result_files:
        row = load_json(path)
        if row.get("status") == "completed":
            runtime.append(row)
    if args.query_id is not None:
        runtime = [row for row in runtime if row.get("query_id") == args.query_id]
    if not runtime:
        raise SystemExit("no completed result JSON files for the requested query")

    closed = run_dir / "closed.json"
    if not args.allow_incomplete and not closed.is_file():
        raise SystemExit("runtime is not closed; use --allow-incomplete for a diagnostic partial score")

    gold = gold_evidence(args.dataset)
    gold_answers = answers(args.dataset)
    runtime_ids = [row.get("query_id") for row in runtime]
    if len(runtime_ids) != len(set(runtime_ids)):
        raise SystemExit("duplicate query IDs in completed result files")
    unknown = set(runtime_ids) - set(gold) - set(gold_answers)
    if unknown:
        raise SystemExit(f"runtime IDs absent from Gold: {sorted(unknown)[:3]}")

    modes = {
        "candidate_top30": "candidate_passage_keys",
        "graph_top10": "graph_top10_passage_keys",
        "dense_rerank_top10": "dense_rerank_top10_passage_keys",
        "merged_context": "merged_passage_keys",
        "final_context": "final_context_passage_keys",
    }
    per_query: list[dict[str, Any]] = []
    predictions: list[str] = []
    answer_gold: list[list[str]] = []
    for row in runtime:
        qid = row["query_id"]
        gold_set = gold.get(qid, set())
        selections = {mode: row.get(field) or [] for mode, field in modes.items()}
        selections['final_context'] = row.get('final_context_passage_keys', row.get('sef_filtered_passage_keys', row.get('merged_passage_keys', [])))
        metrics = {mode: evidence_metrics(selected, gold_set) for mode, selected in selections.items()}
        prediction = row.get("answer") or ""
        predictions.append(prediction)
        answer_gold.append(gold_answers.get(qid, []))
        per_query.append({
            "query_id": qid,
            "answer": {"prediction": prediction},
            "metrics": metrics,
            "pre_filter_context_count": row.get("pre_filter_context_count", len(row.get("merged_passage_keys") or [])),
            "post_filter_context_count": row.get("post_filter_context_count", row.get("context_count")),
            "filtered_context_count": row.get("filtered_context_count", 0),
            "context_count": row.get("context_count"),
            "context_characters": row.get("context_characters"),
            "estimated_context_tokens": row.get("estimated_context_tokens"),
            "cost": row.get("cost", {}),
            "runtime": row.get("runtime", {}),
        })

    em_rows = QAExactMatch().calculate_metric_scores(answer_gold, predictions)[1]
    f1_rows = QAF1Score().calculate_metric_scores(answer_gold, predictions)[1]
    for item, em, f1 in zip(per_query, em_rows, f1_rows):
        item["answer"].update({"em": float(em["ExactMatch"]), "token_f1": float(f1["F1"])})

    aggregate: dict[str, Any] = {}
    for mode in modes:
        aggregate[mode] = {}
        for metric in ("cer", "evidence_recall", "evidence_precision", "supporting_evidence_f1"):
            aggregate[mode][metric] = mean([item["metrics"][mode][metric] for item in per_query])
        aggregate[mode]["avg_selected_unique_count"] = mean([item["metrics"][mode]["selected_unique_count"] for item in per_query])
        aggregate[mode]["avg_gold_hits"] = mean([item["metrics"][mode]["gold_hits"] for item in per_query])

    def qa_mean(name: str) -> float:
        return mean([item["answer"][name] for item in per_query])

    runtime_seconds = [safe_number(item["runtime"].get("total_seconds")) for item in per_query]
    runtime_seconds = [x for x in runtime_seconds if x is not None]
    qa_seconds = [safe_number(item["runtime"].get("qa_seconds")) for item in per_query]
    qa_seconds = [x for x in qa_seconds if x is not None]
    retrieval_seconds = [safe_number(item["runtime"].get("graph_retrieval_seconds")) for item in per_query]
    retrieval_seconds = [x for x in retrieval_seconds if x is not None]
    token_fields = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "cached_tokens": 0, "reasoning_tokens": 0}
    token_rows = 0
    for row in runtime:
        usage = (row.get("qa") or {}).get("metadata") or {}
        found = False
        for key in token_fields:
            if isinstance(usage.get(key), (int, float)):
                token_fields[key] += int(usage[key]); found = True
        token_rows += int(found)

    summary = {
        "schema_version": 1,
        "status": "completed_offline_gold_after_runtime" if closed.is_file() else "partial_offline_gold_after_runtime",
        "dataset": args.dataset,
        "run_dir": str(run_dir),
        "runtime_gold_access": "none",
        "gold_access": "offline_only_after_runtime",
        "requested_items": (load_json(run_dir / "run-contract.json").get("limit") if (run_dir / "run-contract.json").is_file() else None),
        "completed_items": len(runtime),
        "failed_items": len(list(failed_dir.glob("*.json"))) if failed_dir.is_dir() else 0,
        "duplicate_completed_ids": 0,
        "answer_metrics": {"em": qa_mean("em"), "token_f1": qa_mean("token_f1"), "denominator": len(per_query)},
        "retrieval_metrics": aggregate,
        "resource_metrics": {
            "qa_usage_rows": token_rows,
            "tokens": token_fields,
            "llm_calls": {"qa_calls": sum(int((x.get("cost") or {}).get("qa_calls", 0) or 0) for x in per_query), "dense_reranker_calls": sum(int((x.get("cost") or {}).get("dense_reranker_calls", 0) or 0) for x in per_query)},
            "latency_seconds": {"total_sum": sum(runtime_seconds), "total_mean": mean(runtime_seconds), "total_p50": percentile(runtime_seconds, 50), "total_p95": percentile(runtime_seconds, 95), "qa_mean": mean(qa_seconds), "graph_retrieval_mean": mean(retrieval_seconds)},
            "context": {"mean_pre_filter_count": mean([x.get("pre_filter_context_count") or 0 for x in per_query]), "mean_post_filter_count": mean([x.get("post_filter_context_count") or 0 for x in per_query]), "mean_filtered_count": mean([x.get("filtered_context_count") or 0 for x in per_query]), "mean_count": mean([x.get("context_count") or 0 for x in per_query]), "mean_characters": mean([x.get("context_characters") or 0 for x in per_query]), "mean_estimated_tokens": mean([x.get("estimated_context_tokens") or 0 for x in per_query])},
        },
        "source_files": {"result_dir": str(result_dir), "gold_answers": str(ROOT / "experiment/shared/00_1000_query" / f"{args.dataset}.jsonl"), "gold_evidence": str(ROOT / "experiment/shared/00_1000_query" / f"{args.dataset}.official_gold_evidence.jsonl")},
        "per_query_output": str(per_query_output),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    per_query_output.parent.mkdir(parents=True, exist_ok=True)
    per_query_output.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in per_query), encoding="utf-8")
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.write_back:
        by_id = {item["query_id"]: item for item in per_query}
        for path in result_files:
            row = load_json(path)
            if row.get("query_id") not in by_id:
                continue
            row["offline_metrics"] = by_id[row["query_id"]]
            path.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    print(per_query_output)


if __name__ == "__main__":
    main()
