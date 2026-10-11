# SEF full 2x2 collection summary

Completed 12,000/12,000 instances; no unresolved failure or duplicate ID. Threshold 0.3, BERT step4200, three datasets x four arms x 1000 questions.

| Dataset | Comparison | Delta F1 (pp) | Context reduction | Gold retained |
|---|---|---:|---:|---:|
| hotpotqa | native20-sef minus native20 | -4.47 | 73.12% | 90.71% |
| hotpotqa | dcd-sef minus dcd-all | -5.06 | 65.17% | 90.81% |
| two_wiki | native20-sef minus native20 | -4.64 | 59.48% | 94.65% |
| two_wiki | dcd-sef minus dcd-all | -0.37 | 56.44% | 94.77% |
| musique | native20-sef minus native20 | -9.46 | 55.46% | 80.34% |
| musique | dcd-sef minus dcd-all | -7.24 | 53.79% | 80.83% |

## Decision

No global quality promotion. 2Wiki DCD+SEF is close in answer F1, but HotpotQA and MuSiQue incur larger losses. Do not equate all removed context with noise.

## Artifacts
- Report: `/home/kaibo/DCF-RAG/DCF-RAG/experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-threshold030-full-v1/collected-metrics/report.md`
- Complete metrics: `/home/kaibo/DCF-RAG/DCF-RAG/experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-threshold030-full-v1/collected-metrics/all-metrics.json`
- CSV: `/home/kaibo/DCF-RAG/DCF-RAG/experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-threshold030-full-v1/collected-metrics/arms.csv`

## Limitations
- All EM/F1/evidence aggregates use the full 1000 per dataset/arm; completed=12000, failed=0.
- SEF arms replay exactly matching ordered upstream candidate keys. Their item latency excludes upstream retrieval and is NOT an end-to-end speedup measurement.
- Recorded calls/tokens come from final successful item artifacts. Earlier failed attempts, old overwritten diagnostics and upstream service work are not a complete billing/token ledger.
- Sum of item runtime is not wall-clock runtime under concurrency. Execution was resumed across outages, and worker count changed from 5 to 8.
- First 100 items per arm were reused from smoke100 and have earlier trace schema. Inference model/checkpoint service deployments changed operationally; artifact manifests do not prove identical underlying QA server weights across every restart.
- Answer parser evolved during the run. Explicit final fields and long normal-stop answers are scored as predictions; format violations are recorded where available. Older trace schema may undercount these violations.
- Non-gold passage removal is a label-based proxy for noise suppression, not proof those passages are semantically irrelevant.
- Threshold 0.3 was human-selected after examining smoke10: exploratory rather than independent held-out threshold selection.
- Recall@k is macro gold-passage recall within the first k ordered contexts. coverage@5 is the same passage-level recall convention; full_support@5 means all gold passages appear within first 5.
- All three dataset means have equal weight in macro summaries. Evidence data is read only offline by this collector.
