#!/usr/bin/env python3
"""Aggregate per-query offline metrics written into end-to-end result JSON files.

This script performs no model calls and does not read Gold. Run the scorer first
with ``--write-back`` so each completed result contains ``offline_metrics``.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
DATASETS = ("hotpotqa", "musique", "two_wiki")
MODES = ("candidate_top30", "graph_top10", "dense_rerank_top10", "merged_context")
EVIDENCE_METRICS = ("cer", "evidence_recall", "evidence_precision", "supporting_evidence_f1")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def number(value: Any) -> float | None:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def mean(values: list[Any]) -> float | None:
    clean = [number(x) for x in values]
    clean = [x for x in clean if x is not None]
    return float(np.mean(clean)) if clean else None


def percentile(values: list[Any], p: float) -> float | None:
    clean = [number(x) for x in values]
    clean = [x for x in clean if x is not None]
    return float(np.percentile(clean, p)) if clean else None


def bootstrap_ci(values: list[Any], seed: int, iterations: int = 10000) -> list[float] | None:
    clean = np.asarray([number(x) for x in values if number(x) is not None], dtype=float)
    if not len(clean):
        return None
    rng = np.random.default_rng(seed)
    means = np.empty(iterations, dtype=float)
    for i in range(iterations):
        means[i] = rng.choice(clean, size=len(clean), replace=True).mean()
    return [float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=DATASETS, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--allow-incomplete", action="store_true")
    parser.add_argument("--bootstrap-seed", type=int, default=20261005)
    args = parser.parse_args()

    run_dir = args.run_dir.resolve()
    result_dir = run_dir / "results"
    output = (args.output or run_dir / "offline-summary.json").resolve()
    if not result_dir.is_dir():
        raise SystemExit(f"missing result directory: {result_dir}")

    contract_path = run_dir / "run-contract.json"
    contract = load_json(contract_path) if contract_path.is_file() else {}
    closed_path = run_dir / "closed.json"
    if not args.allow_incomplete and not closed_path.is_file():
        raise SystemExit("runtime is not closed; use --allow-incomplete for a partial summary")

    files = sorted(result_dir.glob("*.json"))
    rows: list[dict[str, Any]] = []
    missing_metrics: list[str] = []
    for path in files:
        row = load_json(path)
        if row.get("status") != "completed":
            continue
        metrics = row.get("offline_metrics")
        if not isinstance(metrics, dict):
            missing_metrics.append(row.get("query_id", path.stem))
            continue
        rows.append(row)

    if not rows:
        raise SystemExit("no completed result files with offline_metrics; run score_end_to_end_full.py --write-back first")

    def metric_values(mode: str, metric: str) -> list[Any]:
        return [((row["offline_metrics"].get("metrics") or {}).get(mode) or {}).get(metric) for row in rows]

    retrieval: dict[str, dict[str, Any]] = {}
    for mode_index, mode in enumerate(MODES):
        retrieval[mode] = {}
        for metric_index, metric in enumerate(EVIDENCE_METRICS):
            values = metric_values(mode, metric)
            retrieval[mode][metric] = {
                "mean": mean(values),
                "bootstrap_95_ci": bootstrap_ci(values, args.bootstrap_seed + mode_index * 100 + metric_index),
                "denominator": len([x for x in values if number(x) is not None]),
            }
        retrieval[mode]["avg_selected_unique_count"] = mean([((row["offline_metrics"].get("metrics") or {}).get(mode) or {}).get("selected_unique_count") for row in rows])
        retrieval[mode]["avg_gold_hits"] = mean([((row["offline_metrics"].get("metrics") or {}).get(mode) or {}).get("gold_hits") for row in rows])

    answer_em = [((row["offline_metrics"].get("answer") or {}).get("em")) for row in rows]
    answer_f1 = [((row["offline_metrics"].get("answer") or {}).get("token_f1")) for row in rows]
    runtime = [row.get("runtime") or {} for row in rows]
    qa_meta = [((row.get("qa") or {}).get("metadata") or {}) for row in rows]
    cost = [row.get("cost") or {} for row in rows]

    tokens = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens", "cached_tokens", "reasoning_tokens"):
        tokens[key] = int(sum(number(meta.get(key)) or 0 for meta in qa_meta))

    calls = {
        "qa_calls": int(sum(number(x.get("qa_calls")) or 0 for x in cost)),
        "dense_reranker_calls": int(sum(number(x.get("dense_reranker_calls")) or 0 for x in cost)),
        "llm_calls_total_recorded": int(sum(number(x.get("llm_calls_total")) or 0 for x in cost)),
    }

    summary = {
        "schema_version": 1,
        "status": "completed_offline_summary" if closed_path.is_file() else "partial_offline_summary",
        "dataset": args.dataset,
        "run_dir": str(run_dir),
        "runtime_gold_access": "none",
        "gold_access": "offline_metrics_embedded_in_result_files",
        "requested_items": contract.get("limit"),
        "completed_runtime_items": len(files),
        "scored_items": len(rows),
        "missing_offline_metrics_items": len(missing_metrics),
        "missing_offline_metrics_query_ids": missing_metrics,
        "failed_items": len(list((run_dir / "failed").glob("*.json"))) if (run_dir / "failed").is_dir() else 0,
        "answer_metrics": {
            "em": {"mean": mean(answer_em), "bootstrap_95_ci": bootstrap_ci(answer_em, args.bootstrap_seed + 9000), "denominator": len(answer_em)},
            "token_f1": {"mean": mean(answer_f1), "bootstrap_95_ci": bootstrap_ci(answer_f1, args.bootstrap_seed + 9001), "denominator": len(answer_f1)},
        },
        "retrieval_metrics": retrieval,
        "resource_metrics": {
            "tokens": tokens,
            "llm_calls": calls,
            "latency_seconds": {
                "total_sum": sum(number(x.get("total_seconds")) or 0 for x in runtime),
                "total_mean": mean([x.get("total_seconds") for x in runtime]),
                "total_p50": percentile([x.get("total_seconds") for x in runtime], 50),
                "total_p95": percentile([x.get("total_seconds") for x in runtime], 95),
                "graph_retrieval_mean": mean([x.get("graph_retrieval_seconds") for x in runtime]),
                "dense_retrieval_mean": mean([x.get("dense_retrieval_seconds") for x in runtime]),
                "dense_rerank_mean": mean([x.get("dense_rerank_seconds") for x in runtime]),
                "qa_mean": mean([x.get("qa_seconds") for x in runtime]),
            },
            "context": {
                "mean_count": mean([row.get("context_count") for row in rows]),
                "mean_characters": mean([row.get("context_characters") for row in rows]),
                "mean_estimated_tokens": mean([row.get("estimated_context_tokens") for row in rows]),
            },
        },
        "source": {
            "result_dir": str(result_dir),
            "contract": str(contract_path) if contract_path.is_file() else None,
            "closed": str(closed_path) if closed_path.is_file() else None,
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
