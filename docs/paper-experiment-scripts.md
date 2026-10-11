# Paper experiment scripts: first implementation batch

Baseline: 898b502. Running v3 full runner was not modified. All outputs are isolated; frozen snapshots/data remain read-only.

## Implemented

- `offline_analysis_common.py`: canonical ID checking, per-item completeness, Gold-after-runtime evidence loading.
- `analyze_dcd_candidates.py`: native10/20, raw dense10, reranked dense10, merged DCD, Native-matched from same native ranking; gold-source decomposition and questions whose full chain is completed by the other channel.
- `analyze_sef_hops.py`: snapshot-paired SEF deletion/error metrics; MuSiQue 2/3/4hop; actual final context, answer deltas, candidate miss/filter false negatives/final non-gold fractions with explicit denominators.
- `paired_statistics.py`: question-paired bootstrap 95% CI, Wilcoxon and exact McNemar; separate Holm family over three datasets for each comparison/metric. Nonsignificance is NOT noninferiority.
- `run_candidate_processing_controls.py`: snapshot-only All/RRF-order/BGE-rerank-order. No evidence deletion. Default dry planning, explicit `--execute` for local inference. Read-only corpus contexts; no index/model loading. Success-item resume requires matching control fingerprint. Costs are sorting+QA replay, not end-to-end.

## Commands

```bash
PY=/home/kaibo/miniconda3/envs/dcf-rag/bin/python
R=experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-v1

$PY experiment/experiment_script/dcfrag/analyze_dcd_candidates.py --dataset hotpotqa --run-dir "$R/smoke-100/dcd-all/hotpotqa" --output "$R/paper-analysis-new/dcd/hotpotqa"
$PY experiment/experiment_script/dcfrag/analyze_sef_hops.py --dataset musique --baseline-dir "$R/smoke-100/dcd-all/musique" --sef-dir "$R/smoke-100/dcd-sef/musique" --output "$R/paper-analysis-new/sef/musique"
$PY experiment/experiment_script/dcfrag/paired_statistics.py --root "$R" --stage smoke-100 --output "$R/paper-analysis-new/statistics" --bootstrap 10000

# Dry plan only. New runtime experiments require the applicable execution gates/authorization.
$PY experiment/experiment_script/dcfrag/run_candidate_processing_controls.py --dataset hotpotqa --snapshot-dir "$R/smoke-100/dcd-all/hotpotqa" --mode rrf-order --output "$R/controls-new/rrf/hotpotqa"
```

Output analysis dirs must be new; scripts refuse overwriting historical summaries. Each analysis writes summary.json and per-query.jsonl. Model controls write results/<query>.json and failures, compatible with offline scorer. RRF combines native10 and FINAL reranked dense10 ranks with constant60; absent channel contributes0, ties retain original merged order.

## Validation performed

Synthetic tests: evidence metrics, same-snapshot Native-matched and four gold source labels, hop parsing, Holm correction, bootstrap degeneracy, McNemar no-discordance, stable RRF evidence set.

All three offline analysis scripts ran on actual v3 smoke100 snapshots for all three datasets; statistics used10,000 bootstrap repetitions. Outputs:
`experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-v1/paper-analysis-v1/`

No model calls were made. This validates script execution/accounting, not a new quality promotion. Full analyses must wait for complete v3 full artifacts.

## Second implementation batch

- `run_dcd_sensitivity.py`: standalone retrieval-only collector. Once per query obtains Native30 and Dense50, then scores raw10/20/30/50 with complete reranker permutations. Produces Native/Dense5/15,10/10,15/5 variants from same rankings; one dataset-shared sealed index, worker-local HTTP response state; rejects missing candidates and invalid permutations. Default dry plan; `--execute` starts local retrieval calls, no QA. Each per-query result immediately persists; matching fingerprint success files are skipped on resume.
- `score_dcd_sensitivity.py`: offline CRecall/FCR/precision/unique count from sensitivity snapshots. EM/F1 explicitly N/A until a separately registered QA replay is run.
- `audit_baseline_comparability.py`: conservative manifest checks. Missing identity fields stay unknown; optional explicit dotted-path field map lets authors connect evidence-backed schema differences. No automatic equivalence from similar model names or similar scores. Real old Top5-vs-current-Native20 audit returned `not_established` as expected.
- `benchmark_sef_runtime.py`: warm-service HTTP scoring benchmark using exact snapshot passage texts; records request count, wall time, throughput, p50/p95 and server batching counters. One warm-up is counted separately. No QA or local model weights. Does not measure cold load or full RAG latency.

Examples (dry plans; no model calls unless `--execute`):

```bash
$PY experiment/experiment_script/dcfrag/run_dcd_sensitivity.py --dataset two_wiki --limit 100 --workers 5 --output /tmp/sensitivity-new
$PY experiment/experiment_script/dcfrag/score_dcd_sensitivity.py --dataset two_wiki --run-dir /tmp/sensitivity-new --output /tmp/sensitivity-score-new
$PY experiment/experiment_script/dcfrag/benchmark_sef_runtime.py --snapshot-dir "$R/smoke-100/dcd-all/hotpotqa" --checkpoint /absolute/path/to/step2520 --output /tmp/sef-benchmark-new
```

Validation: six synthetic tests passed; sensitivity dry plan printed all six variants and 400 reranker calls for100queries; benchmark dry plan resolved1404actual candidates across100queries. No model call was made in these checks. Live sensitivity and benchmarks remain unexecuted; default dry-run output is a plan, not completed experiment evidence.

## Remaining work

1. Sensitivity QA replay for answer-side F1 trends; current collector/scorer is retrieval-only.
2. Truly matched end-to-end latency benchmark and cold-load timing. HTTP warm filtering measurements cannot fill an end-to-end speedup claim.
3. Negative strategy dataset/train variants only if the manuscript retains that comparison claim.
4. Supply evidence-backed mappings for each baseline manifest and resolve unknown prompt/model revisions before claiming comparability.

## Caveats

Native20 derived within a DCD graph snapshot is for retrieval attribution and is not assumed identical to a separately run Native20 arm. Binary Gold tests must fail on missing labels. Source-order permutations must be recorded; ordinary SEF keeps order. Control runner rejects incomplete reranker output instead of silently falling back. No test Gold enters controls.
