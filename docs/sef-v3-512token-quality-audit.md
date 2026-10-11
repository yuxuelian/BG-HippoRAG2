# SEF v3 full-input <=512 token quality audit

## Scope and verdict

Audited the rebuilt v3 after introducing full XML input length filtering. Structural and source-label audit passed. Suitable for a controlled training trial with weak-negative caveats; not proof that all non-gold paragraphs are irrelevant. This report does not itself approve the training gate or delete v2.

## Identity

- Train JSONL SHA256: fa04f9635b8a2a383ca126a18afd06e140fc5303770a6196fc98e99cf0d2ba1b
- Validation JSONL SHA256: 7b213d9575b376a799bf381bc72177f6b47ee5c996cacbe395b720e798063346
- Tokenizer: local BERT-base-uncased; XML tags plus CLS/SEP included; no truncation.
- No model inference, training or runtime evaluation Gold was used for sample judgments.

## Full checks

| Check | Result |
|---|---|
| Train / validation pairs | 54,000 / 6,000 |
| Per-dataset train / validation | 18,000 / 2,000 |
| Positive:negative per query | 1:1, all original gold retained |
| MuSiQue training 2/3/4-hop pairs | 6,000 / 6,000 / 6,000 |
| MuSiQue validation 2/3/4-hop pairs | 664 / 672 / 664 |
| Inputs exceeding 512 BERT tokens | 0 / 0 |
| Maximum token count | 512 / 512 |
| Duplicate query-context pairs | 0 / 0 |
| Conflicting labels on identical pairs | 0 / 0 |
| Train/validation exact pair intersection | 0 |
| Original train question/gold/answer identity | verified |
| Frozen 3,000 evaluation question ID/hash exclusion | passed |
| Own gold, same title, answer/alias, near-duplicate negative exclusion | passed |

Training query count 11,502; validation query count 1,282. MuSiQue train query counts 1,500/1,000/750; validation 166/112/83. Balance is by pair count, not query count.

## Limited stratified content review

Reviewed 60 deterministic stratified query-context rows (30 positive, 30 negative). For long paragraphs the displayed excerpt was reviewed; this is not full expert annotation or a statistical estimate of semantic label accuracy.

- The known Eric Rudolph answer-entity negative is no longer selected. Current Gunpowder Plot negative concerns a different historical event.
- Women Without Names (1940) is a plausible disambiguation negative for a question explicitly about the 1950 film.
- William Friedkin and the 1970 Boys in the Band are plausible distractors for the explicitly dated 2020 film question; year disambiguation matters.
- Bridge positives remain present: e.g. Hidden Valley Farm establishes Maryland, and Chopin establishes Warsaw. Positives need not independently answer the entire composed question.
- Christopher Columbus negative for a question asking the explorer's father is related background, but the inspected paragraph lacks the father relation. This remains a weak negative, not certified irrelevant.
- The Mayflower Society contains a shared voyage year but not the exact sailing date; related background remains a semantic ambiguity.
- No equally clear direct-answer false negative was established in this limited revised sample. Do not claim zero full-dataset contamination.

## Distribution warnings

Mean full-input tokens (positive / negative):

| Dataset | Train | Validation |
|---|---:|---:|
| HotpotQA | 135.43 / 169.95 | 134.77 / 172.71 |
| 2Wiki | 142.71 / 181.59 | 138.60 / 180.71 |
| MuSiQue | 156.39 / 188.11 | 154.18 / 185.67 |

Negatives remain longer on average. Answer-aware exclusions and same-source mining may create an easier validation distribution than online retrieval. These are sampling limitations, not evidence of test leakage. A held-out candidate-distribution/length-matched evaluation is needed before a runtime-quality claim.

Excluding an entire question with any long gold prevents partial evidence groups but biases the dataset toward short-evidence questions. 2Wiki had 1,270 train-source and 134 validation-source question groups excluded by this rule (pool exclusions, not final selected counts). Online contexts can still exceed 512; the runtime service currently truncates them, so the training fix alone does not solve deployment truncation.

## Recommendation

Proceed only as a recall-focused training trial with the predeclared 98% overall / 95% group positive-recall criteria and explicit weak-negative deletion metric. Independently validate end-to-end quality on unchanged candidate snapshots. Do not keep rebuilding indefinitely to chase zero apparent errors in a small sample, and do not claim downstream success from structural audit alone.

## Artifacts

- SEF/dataset/versions/v3/audit.json
- SEF/dataset/versions/v3/quality-distribution-audit.json
- SEF/dataset/versions/v3/audit-samples.jsonl
