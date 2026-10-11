# SEF full error attribution (offline)

## Method

Paired candidate snapshots, frozen threshold 0.3, checkpoint4200. No new inference, training, or threshold selection. Associations below are diagnostic, not causal proof.

## Query-level evidence deletion and answer changes

| Dataset/arm | Queries losing gold | Mean ΔF1 in gold-loss queries | Mean ΔF1 in remaining queries | Full chains broken |
|---|---:|---:|---:|---:|
| hotpotqa/native20-sef | 172 | -34.45 pp | 1.75 pp | 172 |
| hotpotqa/dcd-sef | 170 | -36.61 pp | 1.40 pp | 169 |
| two_wiki/native20-sef | 118 | -41.35 pp | 0.27 pp | 106 |
| two_wiki/dcd-sef | 114 | -32.65 pp | 3.78 pp | 104 |
| musique/native20-sef | 340 | -28.34 pp | 0.27 pp | 200 |
| musique/dcd-sef | 333 | -25.01 pp | 1.64 pp | 203 |

## Findings

- Gold deletion strongly concentrates answer regression. In DCD+SEF, HotpotQA loses gold in 170 queries, MuSiQue in 333; non-gold-deletion groups have average F1 gains rather than losses.
- This supports evidence-preservation failure as the dominant observed mechanism, not that all filtering is harmful.
- Truncation is not the primary explanation: HotpotQA all candidate gold inputs fit within 512; MuSiQue only 10 gold inputs exceed 512 and 8 are removed, versus 370 removed gold occurrences in DCD+SEF.
- Gold scores are often confidently low: 114 of 178 removed HotpotQA DCD gold occurrences score <0.1; MuSiQue 250 of 370 score <0.1. This is not just a marginal threshold error. Do not tune threshold on these test Gold records.
- MuSiQue training positives: 2hop=5845 (64.94%), 3hop=2336 (25.96%), 4hop=819 (9.10%). Test query mix: 2hop=519 (51.9%), 3hop=311 (31.1%), 4hop=170 (17.0%). Pair and query proportions have different denominators, so this is a distribution warning, not a direct calibrated comparison.
- Training v2 final pair capping can truncate a query group: validation MuSiQue question 2hop__468121_62776 keeps 1 of 2 original gold pairs. No partial query detected in train. Single validation defect is real but does not explain large full-run regressions.
- Non-gold is used as negative labeling by exclusion from the annotated gold set, not verified semantic irrelevance. This weak-negative supervision may conflict with a noise-filter task; verification is needed before stronger claims.

## Representative MuSiQue failure

- ID: 3hop1__783711_503371_21711
- Question: When was the Palau de la Generalitat in the city where Martin of the region where Urries is located constructed?
- Before: 15th century
- After: The provided text does not contain information regarding the construction date of the Palau de la Generalitat.
- Removed gold score: 0.0612; input length: 161 tokens.
- Gold context: Gothic architecture
The Palais des Papes in Avignon is the best complete large royal palace, alongside the Royal palace of Olite, built during the 13th and 14th centuries for the kings of Navarre. The Malbork Castle built for the master of the Teutonic order is an example of Brick Gothic architecture. Partial survivals of former royal residences include the Doge's Palace of Venice, the Palau de la Generalitat in Barcelona, built in the 15th century for the kings of Aragon, or the famous Conciergerie, former palace of the kings of France, in Paris.

## Next candidate recommendations

1. Keep current model/artifacts frozen; no further test-set threshold optimization.
2. On training/dev data, audit indirectly supporting/bridge positives and potentially false-negative hard negatives; preserve full query groups during quota selection.
3. Train a recall-oriented classifier with false-negative cost explicitly increased, compare PR curves and gold retention on validation rather than selecting solely pair F1 at 0.5.
4. Consider high-hop coverage and candidate-set distribution shift using TRAIN-only DCD hard negatives as a separately registered alternative, not a silent protocol change.
5. Validate any fallback/retention floor using development data. Fixed extra contexts increase cost and cannot be called a free improvement.
6. Re-evaluate all checkpoints on the same validation data; step4200 is best among three evaluated checkpoints only, not proven best among all 19.

Full machine-readable diagnostic: experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-threshold030-full-v1/collected-metrics/sef-error-attribution.json
