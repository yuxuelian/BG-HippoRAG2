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

## Third implementation batch

- `replay_sensitivity_qa.py`: one variant at a time, reads sensitivity snapshots and exact read-only corpus/index TEXT fields, generates QA only when `--execute` is supplied. Output compatible with `score_end_to_end_full.py`; no Gold runtime; config, question and ordered candidate sequences fingerprinted for resume. No candidate reranking or retrieval is repeated. Timings are QA replay, not full retrieval latency.
- `SEF/ft_script/09_build_random_negative_control.py`: deterministic random context-occurrence negatives matched to all v3 positive rows/query split/pair IDs/hop quotas. Same train context pool and exclusions (512 tokens, own gold/title, answer/alias, near duplicate). No model calls. Fails if negatives cannot be filled without changing query groups. New output only.
- `SEF/ft_script/10_plan_negative_strategy_training.py`: verifies identical positive rows and query/label/ID inventories, publishes dense/random configs with same initial BERT, training loss and recall-constrained selection objective. Never starts training automatically.

```bash
# Dry QA replay plan (without --execute):
$PY experiment/experiment_script/dcfrag/replay_sensitivity_qa.py --dataset two_wiki --snapshot-dir /tmp/sensitivity-new --variant native10-raw50-dense10 --output /tmp/sensitivity-qa-new

# Offline random-control data generation; no model inference:
python SEF/ft_script/09_build_random_negative_control.py --source SEF/dataset/versions/v3 --output SEF/dataset/controls/v3-random-negatives-seed43
python SEF/ft_script/10_plan_negative_strategy_training.py --random-root SEF/dataset/controls/v3-random-negatives-seed43/pairs --output /tmp/sef-negative-strategy-configs
```

Eight synthetic tests passed. QA replay dry plan checked using a temporary variant schema built from existing successful100-query snapshots; no model calls or permanent runtime artifacts. Full random dataset construction and control training have NOT been executed.

## Fourth implementation batch

- `benchmark_pipeline.py`: complete live retrieval/filter/QA comparison via unchanged main runner, four arms, independent fresh output/cache directories; wall clock includes subprocess/index initialization. Captures SEF service state before/after, completion/failure and cache hits. `--sef-state cold|warm` validates ONLY SEF initial loaded state; it never resets another job's service. Cold timing includes first load and queueing, not an isolated pure model-load latency estimate. Independent retrieval is suitable for cost measurement but not strict paired quality attribution. Main runner output ownership restrictions still apply: output must remain in its experiment workspace.
- `run_sef_fallback_control.py`: reads saved SEF labels/probabilities; enabled retains highest-probability context for empty selection, disabled produces an actual question-only empty-context prompt. No inference/Gold required to choose contexts; only explicit execution generates QA. Use fresh output and offline scorer. This control is not a reranker or artificial Top-K policy. If empty-selection count is zero, there is no mechanism difference and a new generation comparison is not necessary.
- `SEF/ft_script/11_run_negative_strategy_training.py`: explicit, sequential CUDA0 dense/random training queue, checks matched positives/query split and identical training+selection policies. Requires >=10GiB free GPU headroom; never stops unrelated jobs. Calls existing trainer, collects selected checkpoint metrics into comparison.json. Uses validation-constrained selection, not a test estimate.

```bash
# Plans only; --execute triggers model calls/train.
$PY experiment/experiment_script/dcfrag/benchmark_pipeline.py --dataset two_wiki --limit 10 --output "$R/latency-new" --sef-state as-is
$PY experiment/experiment_script/dcfrag/run_sef_fallback_control.py --sef-snapshot-dir "$R/smoke-100/dcd-sef/hotpotqa" --fallback disabled --output "$R/fallback-disabled-new"
python SEF/ft_script/11_run_negative_strategy_training.py --config-dir /tmp/sef-negative-strategy-configs --output SEF/outputs/negative-control-queue-new
```

Nine synthetic tests passed; complete-pipeline dry plan reports40QA calls for10queriesx4arms; fallback dry plan on real HotpotQA smoke100 reports0empty cases. No new model calls, training, service reset or running full-script change occurred. These new entry points need live protocol/endpoint and recovery validation before being described as fully accepted experiment tools.

## Remaining work

1. Execute and audit all supplemental experiments under registered gates/frozen configs. Script implementation does not fill unexecuted paper cells.
2. Benchmark SEF cold/warm conditions on a dedicated service. Current before/after accounting cannot isolate unrelated clients, pure load time or OS/LLM-cache coldness; do not claim these measurements.
3. Audit random-control data before launching matched training. Failed queues need per-arm recovery from existing trainer step checkpoints; do not overwrite prior output or implicitly retrain completed arms.
4. Supply evidence-backed mappings for baseline identities and resolve unknown prompt/model revisions before claiming comparability.
5. Model-control scripts currently use fresh outputs; their live failure recovery/complete token accounting needs acceptance testing. Full production pipeline already has its own resumable item recovery.

## Caveats

Native20 derived within a DCD graph snapshot is for retrieval attribution and is not assumed identical to a separately run Native20 arm. Binary Gold tests must fail on missing labels. Source-order permutations must be recorded; ordinary SEF keeps order. Control runner rejects incomplete reranker output instead of silently falling back. No test Gold enters controls.
