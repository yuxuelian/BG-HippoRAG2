# SEF threshold 0.30 candidate

- Rollback baseline: 8331731.
- User-requested change: retain SEF probability >= 0.30; delete probability < 0.30.
- Checkpoint: checkpoint-step-00004200, unchanged.
- Input protocol: <question>{question}</question><context>{context}</context>.
- No retraining or changes to ranking, candidate budget, or fallback.
- Hypothesis: more conservative filtering reduces supporting-evidence false negatives, at the cost of retaining more irrelevant context.
- Prior threshold 0.50 smoke results remain immutable under paired-2x2-b47c7e8.
- This threshold change was requested after examining smoke-10 evaluation results; it is exploratory/post-evaluation, not an independently validation-selected threshold. Do not claim an unbiased confirmatory result or a validation-selected threshold.
- New output root: experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-threshold030-v1.
- Gates: same canonical first query, then first 10 queries per dataset; no automatic mixing with threshold 0.50 results. Only proceed to smoke-100 under the applicable gates/explicit authorization. No full run authorized.
- Runtime does not receive Gold; Gold is used only for offline metrics.
- Quality champion: no promotion on configuration change alone; pending validation.
