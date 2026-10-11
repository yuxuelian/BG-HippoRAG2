# SEF v3 data-quality audit

## Verdict

Structural integrity passed. The rebuilt dataset is suitable for a controlled training trial with explicit weak-negative and sampling-bias limitations. This is not a certificate that all 30,000 negative labels are semantically irrelevant, nor a downstream-quality promotion. This audit does not itself release the background training gate.

## Full checks

- Train 54,000 pairs; validation 6,000; each dataset 18,000/2,000.
- Each query retains all answerable-source gold positives plus equal-count negatives.
- MuSiQue answerable=True only, gold count equals hop count.
- Train MuSiQue pairs: 2/3/4-hop = 6,000/6,000/6,000.
- Validation MuSiQue pairs: 664/672/664. Balance is by pairs, not queries.
- Fixed 3,000 evaluation question IDs and normalized question hashes excluded.
- Train/validation question-hash intersection and exact query-context intersection: 0.
- Blank query/context fields: 0. Conflicting labels for identical query/context hashes: 0.
- All XML input strings and context hashes verified.
- All negatives pass own-gold, same-title, known source answer/alias and near-duplicate exclusion checks.

## Sample review

Reviewed 60 deterministic stratified rows (30 positive and 30 negative), including train and validation, both other datasets and all MuSiQue hop groups. Displayed context excerpts were reviewed alongside original gold/answer records for previously flagged examples. This is a limited content review, not an independent expert annotation study or a statistical false-negative estimate.

- HotpotQA question 5a8d7d9655429941ae14dfd5: negative Eric Rudolph is removed. Current negatives Germaine Lindsay/Gunpowder Plot describe different bombing events; source answer remains Eric Robert Rudolph.
- MuSiQue prior incomplete-gold failure is fixed by answerable=True source membership and hop-count assertions.
- Validation example Economy of Switzerland contains generic global rankings but not the specific European Union innovation judgment in the query gold. Related background remains ambiguous, not proven irrelevant.
- The Mayflower Society gives background year 1620, not the exact September 6 sailing date. It is not an exact alternative answer paragraph, but may still be related context.
- Positive samples include indirect bridge evidence, e.g. Hidden Valley Farm -> Maryland, as intended for multi-hop support.
- No equally clear direct-answer false negative was established in the revised 30-negative sample. Do not interpret this as zero contamination in the full dataset.

## Token lengths (untruncated local BERT tokenizer)

| Split | Dataset | Positive inputs >512 | Negative inputs >512 |
|---|---|---:|---:|
| train | HotpotQA | 0/9000 | 169/9000 |
| train | 2Wiki | 282/9000 | 216/9000 |
| train | MuSiQue | 12/9000 | 197/9000 |
| validation | HotpotQA | 1/1000 | 20/1000 |
| validation | 2Wiki | 31/1000 | 18/1000 |
| validation | MuSiQue | 1/1000 | 22/1000 |

Training has 294 positive inputs >512 (1.09% of positives), validation has 33 (1.10%). Right truncation can remove needed evidence or the closing tag for those inputs; length alone does not establish evidence loss. No model inference was invoked to compute these lengths.

## Limitations

1. Answer-aware exclusions make every negative omit known answer aliases, while many positives contain them. Answer text is NOT passed as a separate model input, so this is not test leakage; however, the sampling distribution may be easier than runtime retrieval and validates the same mining heuristic.
2. Negative contexts are generally longer than positives (train means: HotpotQA 178.7 vs 135.4; 2Wiki 192.6 vs 159.5; MuSiQue 197.9 vs 156.7 tokens), creating a possible superficial length cue. No evidence yet that the model exploits it.
3. Train/validation are question-disjoint, not globally context-disjoint; both mine negatives from the same train-derived context pool. This is a question-generalization protocol, not unseen-document evaluation.
4. MuSiQue hop pairs are balanced, but train query counts are 1500/1000/750. Do not claim query balance.
5. v3 reuses v2 train context-index occurrences; query gold for labeling is corrected, but the old pool need not contain every corrected gold document. It is a negative reservoir, not a complete updated training corpus.
6. Weak negatives can be related or partially supportive even after heuristics; additional review and recall-focused validation remain necessary.

## Next step

A controlled BERT training trial is justified, with predeclared validation positive-recall targets and group guards. Report weak-negative deletion rate separately from downstream noise reduction, and perform same-snapshot end-to-end evaluation before claiming improved RAG quality. Never tune on the fixed experiment Gold.

## Artifacts

- SEF/dataset/versions/v3/audit.json
- SEF/dataset/versions/v3/quality-distribution-audit.json
- SEF/dataset/versions/v3/audit-samples.jsonl
