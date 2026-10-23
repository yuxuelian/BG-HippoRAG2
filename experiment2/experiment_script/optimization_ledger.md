# Seed42 independent replication ledger

- Candidate: seed42-replication-v1; baseline source349b69d; initial adapterae280c0, init fixes89ac7f1, first-arm queuecf1db99; remaining queuebfc1830; resume accounting1da8658 and bounded budget fixesdde6503, score idempotence8915822.
- Scope: infrastructure/cache repair and independent resampling validation, no parameter tuning; first complete method followed by other arms. Do not promote a new quality champion based on resampling alone.
- Fixed data: each dataset first1000 of seed42 sample2000, dataset-local corpus9819/6375/11515 documents, new sealed OpenIE Qwen indexes. Runtime id/question only; Top20 and plans cache authoritatively ID-bound.
- Endpoint/model: local Qwen3.5-9B-AWQ-4bit QA9999; bge-m3 embedding12001; bge-reranker-v2-m3 rerank12002; DeepSeek deepseek-flash external decomposition only on EGR demand.
- Protocol: serial arms/datasets,10 per-process workers, one shared read-only index. User authorized smoke1→full with smoke100 skipped. Failed two connection IDs received explicit additional budget; final tokenizer failure resumed without successful reruns.
- Gold audit: mixed source loading allowed, title/text projection for corpus, question-only decomposition, no Gold fields at runtime decision/model boundaries; Gold evaluator after finalized output. Offline tables recomputed by audit_replication.py.
- Counts:12 conditions×3 datasets×1000=36000; paired3×1000=3000; sharedDense supplementary3×1000 records×3 branches=9000 predictions. All requested IDs reconciled.
- Metrics (EM): Native5 .540/.577/.270; complete .636/.666/.422. Complete gain+9.6/+8.9/+15.2pp. Full-vs-EGR paired differences .022/.015/.000; see final-audit.json for all CI/coverage/cost/diagnostics.
- Frozen H0 snapshot: this seed42 Native5 per-dataset full roots, produced once after first complete condition as user requested, referenced for offline paired audit. Historical seed20260826 H0 is NOT comparable; no mixed-seed quality delta claim.
- Mechanism: sharedNative prefix match all rows, matched-K match all rows, DCS/full complete initial match998/999/998. QA/Dense selections independent, no false strict-snapshot comparison.
- Output roots: experiment2/experiment_results/dense-egr/seed42-replication-v1[-k1/-k5/-b1/-b3]; archive experiment2/sealed/full1000-three-datasets-v1; original run roots preserved by copying.
- Selection: hold (completed independent replication infrastructure/results, not a new champion promotion). Sample-only causal comparison limited by new index extraction and planner protocol differences; no proof of dataset independence.
- Excluded from commits: datasets/indexes/Gold/model caches/runtime traces/logs/credentials/generated reports/PDF. Existing unrelated worktree changes untouched.
