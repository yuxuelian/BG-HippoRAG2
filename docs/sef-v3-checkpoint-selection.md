# v3 SEF checkpoint selection and smoke100 candidate

## Training status

Optimization completed: six epochs, 5,064 optimizer update steps, seed42, full BERT-base-uncased fine-tuning, positive class weight2. Automatic selection originally failed on Transformers legacy LayerNorm gamma/beta versus weight/bias keys. Repair maps these names and uses strict state loading; no weights were retrained. All19 saved step checkpoints were evaluated on the unchanged6000 validation pairs.

## Predeclared selection objective

Overall positive recall >=98%; each dataset and MuSiQue2/3/4-hop positive recall >=95%; maximize weak-negative deletion among eligible checkpoints. Validation is used both for selection and reporting, not independent testing.

Variable validation-selected threshold optimum: step2800 at0.080, recall98%, weak-negative deletion72.70%. This is distinct from the user's fixed deployment threshold0.2.

At fixed0.2, step2520 has highest weak-negative deletion among eligible checkpoints:
- Positive recall98.00%; HotpotQA96.8%, 2Wiki98.2%, MuSiQue99.0%.
- MuSiQue2/3/4hop recall98.49/99.11/99.40%.
- Weak-negative deletion72.07%; precision77.82%; F1 86.75%; AUROC97.01%.
- Terminal step5064 at0.2: recall95.53%, minimum subgroup93.67%, weak-negative deletion84.87%, F1 90.70%, AUROC97.31%; ineligible despite larger F1.

## Candidate execution

Model: SEF/outputs/bert-base-uncased-v3-hopbalanced-recall-seed42/checkpoint-step-00002520.
Threshold0.2 fixed by user. XML input unchanged. Native20 and DCD-All are the no-SEF arms; matching SEF arms consume ordered candidate snapshots. Sequential datasets, one shared index per dataset process, workers8, SEF physical GPU1. All model endpoints local loopback. Runtime Gold access none; offline evidence/answer metrics only after runtime. Old results and their frozen configuration remain separate.

User requested directly smoke10012arms1200instances; prior explicit human-gate-skip authorization remains scoped to this requested smoke100, not a full run. No downstream quality promotion is inferred from validation recall. Output root: experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-v1.

Known limitations: answer-aware weak-negative mining bias; <=512 training query exclusion bias; runtime longer inputs may be truncated; semantic correctness of all weak negatives unverified. Do not optimize on the runtime test Gold. Resources for SEF snapshot arms are replay-only.
