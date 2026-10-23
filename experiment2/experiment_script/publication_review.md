# Experiment2 seed42 publication review

## Scope and verified artifacts
- Goal543123e2: repeat seed42 three-dataset experiment, not claim universal dataset independence.
- Original experiment results and manuscript are read-only dependencies. User worktree changes left untouched.
- Primary archive: experiment2/sealed/full1000-three-datasets-v1 (45306 files); prior intermediate archive retained with -superseded-before-final-audit suffix.
- 36000 main/control/sensitivity results +3000 frozen-evidence paired results; all conditions1000 unique IDs per dataset, no unresolved failed items. Extra sharedDense source control3000 query records with3 QA branches (9000 predictions), covering all source-control table columns.
- Finalized QA uses native Top20 prefixes, validated source/index fingerprints; decomposition only after EGR gate demands plans. Configured deepseek-flash; exact specified prompt. All3000 plans one successful request each;3083 attempts total,83 failures. No further calls in subsequent cached conditions.

## Findings and corrections
P0 fixed: old renderer carried historical numbers, stale paragraphs and incomplete Dense control columns. Replaced result section with aggregate-driven renderer; independent check covers main/ablation/paired/control/cost/Dense tables, duplicate labels/missing refs, preserved CatRAG/PropRAG rows. Additional concurrent edits were detected and snapshots retained under /home/kaibo/DCF-RAG/review/experiment2-seed42; original manuscript hash changed externally, so do not claim a session-long unchanged hash. Every render checks no concurrent change and never writes original.
P1 corrected: DCS/full initial candidates identical only998/999/998 of1000. Independent QA/Dense selection is not frozen initial-answer matching. Paired EGR is independent of standalone EGR; metrics need not match. Source-control conditions are independent supplementary shared candidates, not replacements for module conditions.
P1 corrected: old CatRAG/PropRAG reference rows are not measurements on current seed42 sample. Kept exact row bytes but explicitly excluded from same-sample fairness/causal claims.
P1 corrected: current corpus counts9819/6375/11515; correct sampling2000 without replacement then first1000 with shared RNG order. Updated OpenIE build costs and logical QA call/token scope; excludes decomposition/retrieval/embedding/rerank from QA cost. No latency efficiency claims on shared services.
P1 corrected: no-verifier is same-trace counterfactual from recorded before/after events, not independently rerun online arm; no claims about saved runtime cost.

## Comparability limitations (remain explicit)
- Seed42 validation supports only these fixed corpora/models. Rebuilt OpenIE indexes and uniform DeepSeek planner differ from some historical runs; cannot attribute all changes solely to sample seed.
- DCS source gains and full-vs-EGR differences require paired interval interpretation; no universal significance or dataset-independence claim.
- Failed attempts retained and recovered; explicit budgets recorded. Latest user allowed max5 attempts and skipping; all current conditions ultimately complete, so no skipped denominator adjustment is needed.
- Existing legacy convenience scripts not used for final pipeline may retain historical assumptions; definitive runnable entry points are run_replication_first_arm.sh, run_replication_remaining.py, run_replication_paired.sh, dense_source_control.py, audit_replication.py, seal_replication.py, render_final_paper.py, verify_paper_archive.py. Never invoke obsolete refill_sealed_paper.py (hardcoded historical narration).

## Final checks
- [complete] all run counts/unique IDs and source/order fingerprints
- [complete] Native20 cache and native prefixes, matched context counts
- [complete] paper exact external reference rows and all online table numbers
- [complete] independent final archive inventory read-only SHA audit:45306 files,1332006244 bytes, all hashes/sizes/readonly verified.
- [complete] final multi-pass XeLaTeX/BibTeX and log checks:PDF generated, no undefined references/citations, duplicate labels or overfull warnings; font substitution warnings retained.
- [complete] publication snapshot and provenance seal at experiment2/sealed/full1000-three-datasets-v1-publication. Its review copy predates this final checklist update; authoritative final evidence is archive-verification.json and completed compilation logs.
- [complete] all index-build-cost table rows independently matched to build reports; CatRAG/PropRAG exactly match first saved manuscript snapshot.

Final user paper: /home/kaibo/DCF-RAG/manuscript-zh-experiment2.tex. Compiled PDF: /home/kaibo/DCF-RAG/review/experiment2-seed42/build/manuscript-zh-experiment2.pdf. No unresolved incomplete experimental conditions or skipped questions.
