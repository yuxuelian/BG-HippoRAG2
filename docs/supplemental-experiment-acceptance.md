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

## 2Wiki and MuSiQue live acceptance

Canonical smoke1 then smoke10 executed for All/RRF/BGE on both datasets: all66QA requests completed;22reranker calls,failed0. Same-set permutation checks passed. 2Wiki BGE lost one query (Tony Iob -> Hilary Thayer Hamann; query a96f0a34087911ebbd67ac1f6bf848b6), EM/F1 .8->.7. No defensible implementation repair established; hold that branch before100, do not tune order on Gold. Full per-item ranks/evidence diagnosis saved as `two-wiki-bge-smoke10-diagnosis.json` in supplemental root.

Other branches completed100/100 each,failed0 (500QA/100reranker calls):

| Dataset | Mode | EM | Token-F1 | Evidence Recall | FCR |
|---|---|---:|---:|---:|---:|
| 2Wiki | All | .57 | .641196 | .9575 | .88 |
| 2Wiki | RRF | .60 | .671000 | .9575 | .88 |
| MuSiQue | All | .25 | .375217 | .726667 | .42 |
| MuSiQue | RRF | .29 | .408097 | .726667 | .42 |
| MuSiQue | BGE-order | .29 | .405197 | .726667 | .42 |

Offline10000-resample paired bootstrap (seed42), unadjusted descriptive95% intervals of F1 delta: 2Wiki RRF[-.014921,.078695], MuSiQue RRF[-.001345,.073890], MuSiQue BGE[-.012580,.075734]. These include0; do not claim significance or noninferiority. Hotpot BGE interval[-.060667,-.007000] is unadjusted, not a familywise conclusion. Combined audited metrics and CI sources: supplemental root/controls-summary.json.

All six SEF smoke100 groups (three datasets x Native/DCD) have zero empty selections. Therefore fallback-disabled would use identical contexts on all600existing instances; no extra QA was run solely to test that inactive mechanism. This does not establish no-fallback safety outside this sample. Main full continued into2Wiki Native20-SEF during this pass; no service reset or second index load performed.

## Concurrent offline full audit

While main queue continued2Wiki DCD-All,12003was not listening (SEF not required by this arm). No extra BERT service or index was started. HotpotQA full paired statistics were recomputed over1000canonical items in each of4arms with exact candidate equality for SEF pairs, no missing/extra/failed IDs. Source: v3 full/paper-acceptance-v1/hotpotqa-full-paired/summary.json. SEF Native-pair error analyses completed for both HotpotQA and2Wiki under paper-acceptance-v1/sef-native/.

| HotpotQA full arm | EM | F1 | Mean context count |
|---|---:|---:|---:|
| Native20 | .600 | .744764 |20.000|
| Native20+SEF | .596 | .735515 |7.479|
| DCD-All | .593 | .737113 |14.202|
| DCD+SEF | .583 | .724879 |6.571|

10000-resample unadjusted paired95% intervals (seed42): Native+SEF minus Native F1=-.009248,CI[-.022964,.003977]; DCD+SEF minus DCD F1=-.012234,CI[-.025973,.002018]; DCD+SEF minus Native F1=-.019885,CI[-.035699,-.004532]. These are single-dataset descriptive results, not the final three-dataset multiplicity-controlled analysis. Do not claim quality improvement, significance across the whole study or noninferiority. All HotpotQA1000SEF selections nonempty.

2Wiki completed Native pair: F1 .636674->.634576, EM .553->.556, context20->9.807. Other2Wiki arms pending, so no full2x2aggregate is reported. Context/token reduction is supported, but replay latency must not be interpreted as end-to-end speedup. This pass made0new model calls.

## Not yet executed

- Live DCD sensitivity: would load another dataset index while current full run is active. Deferred to sequential resource-safe execution.
- Sensitivity QA replay: waits for live sensitivity snapshot.
- End-to-end latency benchmark and SEF cold/warm tests: no extra index/model loading while full runs.
- Dense/random training: CUDA0 free1777MiB at check, insufficient for the declared10GiB admission threshold; not started, no unrelated service stopped.
- Fallback controls: HotpotQA source smoke100 had0empty selections; no mechanism difference warrants another100QA calls solely for this dataset.
- All19 checkpoint ranking remains a separate completed validation-only procedure, not a substitute for random-control training.

## Next steps

Complete existing full run, re-audit resource/service identities, then run the remaining independent retrieval/benchmark/training tasks one at a time. Failed controls require protocol/quality review before escalation or an explicit human diagnostic-stage authorization. Structural control-dataset matching does not verify semantic irrelevance of all negatives.
