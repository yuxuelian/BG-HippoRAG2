# Supplemental experiment acceptance: first live pass

Source baseline 87f74d3. Existing v3 full runner unchanged. All model calls local loopback; Gold scoring performed after runtime.

## Passed execution/accounting checks

1. HotpotQA completed full DCD candidate attribution and snapshot-paired SEF error scripts: 1000 canonical rows read, output written under v3 full/paper-acceptance-v1. No new inference.
2. RRF-order and BGE-rerank-order controls: canonical smoke1 then smoke10, each 1/1 and10/10, failed0. Ordered control candidates are permutations of the original merged set; no deletion, no extra passage, no silent reranker fallback. Total22new QA calls and11reranker calls across these runs. No QA token cost multiplier for worker count.
3. Random-negative control constructed offline: 54,000train/6,000validation, same v3 positives/query split/pair IDs/hop quotas. Config planner verified matched positives and inventory. No model calls or training.

## Control quality diagnosis: hold before smoke100

Matched source DCD snapshot's first10: EM0.6, F1 0.7866667, final evidence recall0.95/FCR0.9.
RRF: EM0.5/F1 0.6866667; BGE-order EM0.6/F1 0.69. Both retain full-set evidence recall0.95/FCR0.9. No candidate-ID mapping defect was established.

- RRF regresses Backford Cross road question: baseline A41, control U.S. Route287 despite preserving evidence set.
- BGE-order includes answer wording differences (Harrison County -> Harrison) and other query-level changes recorded in the raw audit.
- Snapshot equality controls retrieval variation, but independently generated QA at a later time is not guaranteed deterministic. Server deployment revision is not pinned by current common config. Do not claim a fully isolated ordering causal effect beyond this observation.
- No runtime policy was tuned using Gold. Stop these controls at10pending reviewed quality/identity diagnosis; do not silently call the lower metrics a passing non-regression gate.

Raw audit: experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/supplemental-acceptance-87f74d3/controls-smoke10-diagnosis.json.
All answer/evidence/resource/protocol groups are in each arm's offline-metrics.json; replay-only resource scope, not end-to-end speedup.

## Subsequent acceptance update

A current same-order QA replay baseline was executed on the same canonical first10: EM0.5/F1 0.6866667, identical to RRF; BGE-order F1 0.69. Thus the earlier0.7867 historical-baseline gap was also present without changing order and cannot be attributed purely to reranking. No policy was tuned on Gold. Historical service revision remains unpinned; this is a comparability limitation rather than a proof of a retrieval defect.

After baseline smoke1 wiring, all three current controls completed smoke100100/100,failed0:

| Control | EM | Token-F1 | Evidence Recall | FCR |
|---|---:|---:|---:|---:|
| Same-order All | 0.65 | 0.796467 | 0.96 | 0.93 |
| RRF-order | 0.64 | 0.789579 | 0.96 | 0.93 |
| BGE-rerank-order | 0.62 | 0.766134 | 0.96 | 0.93 |

Evidence-set invariance holds by construction; ordering can change prefix@k but not full-set recall. RRF deltaF1=-0.69pp; BGE deltaF1=-3.03pp versus current same-order baseline. These are100-query descriptive results, not significance-tested or an authorization for supplemental full runs. Additional311QA calls (All10+All1+three100arms) and100reranker calls completed; along with prior22QA/11reranker, acceptance used333QA/111reranker calls.

Random-negative control full audit passed on54k/6k rows: exact positive rows and query/label/ID inventory preserved, max512, per-query1:1, own-gold/title/answer/near-duplicate exclusions, hop quotas unchanged, holdout exclusion and split disjointness. Negative semantic irrelevance is still a weak-label assumption. Audit: `SEF/dataset/controls/v3-random-negatives-seed43/audit.json`.

## Not yet executed

- Live DCD sensitivity: would load another dataset index while current full run is active. Deferred to sequential resource-safe execution.
- Sensitivity QA replay: waits for live sensitivity snapshot.
- End-to-end latency benchmark and SEF cold/warm tests: no extra index/model loading while full runs.
- Dense/random training: CUDA0 free1777MiB at check, insufficient for the declared10GiB admission threshold; not started, no unrelated service stopped.
- Fallback controls: HotpotQA source smoke100 had0empty selections; no mechanism difference warrants another100QA calls solely for this dataset.
- All19 checkpoint ranking remains a separate completed validation-only procedure, not a substitute for random-control training.

## Next steps

Complete existing full run, re-audit resource/service identities, then run the remaining independent retrieval/benchmark/training tasks one at a time. Failed controls require protocol/quality review before escalation or an explicit human diagnostic-stage authorization. Structural control-dataset matching does not verify semantic irrelevance of all negatives.
