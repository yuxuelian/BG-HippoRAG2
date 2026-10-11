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

## Next batch (not implemented yet)

1. Standalone DCD retrieval sensitivity runner: real raw10/20/30/50 and native/dense5/15,10/10,15/5 with parameters captured in snapshot. Reuse shared sealed index; do not silently truncate raw50 to30. Separate retrieval-only and QA stages.
2. Baseline comparability audit (Top5 vs Native20, model/prompt/budget/corpus/evidence mappings). Existing CatRAG/HippoRAG baseline paths do not automatically establish matched configuration.
3. SEF full online latency benchmark: record service time, batch sizes, cold/warm load and complete query costs. Replay timing cannot prove end-to-end speedup.
4. Training negative strategy experiments only if manuscript keeps that claim; freeze positive/query/hop samples and modify only negatives.

## Caveats

Native20 derived within a DCD graph snapshot is for retrieval attribution and is not assumed identical to a separately run Native20 arm. Binary Gold tests must fail on missing labels. Source-order permutations must be recorded; ordinary SEF keeps order. Control runner rejects incomplete reranker output instead of silently falling back. No test Gold enters controls.
