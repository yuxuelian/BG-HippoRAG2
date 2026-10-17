# Progress

## 2026-02-08
- Cloned Conda environment `dfc-rag` to `dcf-rag`.
- Verified `/home/kaibo/miniconda3/envs/dcf-rag/bin/python` and local project import path.
- Corrected dcfrag index path resolution to use `SEALED.json` native manifest (`gemma-4-E4B-it-AWQ-INT4_bge-m3`).
- Changed dcfrag index provenance and runtime config to `http://127.0.0.1:9999/v1`; updated shared metadata and SEALED hashes, restored metadata permissions to 444.
- Services 9999/12001/12002 are healthy.
- First smoke attempt failed because `conda run` did not receive `PYTHONPATH=src` as intended and imported an older installed HippoRAG; next command must use `conda run -n dcf-rag env PYTHONPATH=src python ...`.
- Smoke-1 hotpotqa completed 1/1 in `dcf-rag` with `PYTHONPATH=src`; output is under `experiment/organized/dcfrag-end-to-end-2026-02-08/results/smoke-1/hotpotqa`.
- Smoke-1 protocol note: index fact-rerank requests `gemma-4-E4B-it-AWQ-INT4`, while endpoint 9999 serves `Qwen3.5-9B-AWQ-4bit`; runtime logs the failure and falls back. User explicitly allowed this mismatch, so the fallback is retained and reported.
- Smoke-10 hotpotqa completed 10/10 under `experiment/experiment_results`; EM=0.60, Token-F1=0.7867, merged evidence recall=0.95.
- Smoke-100 hotpotqa completed 100/100 under `experiment/experiment_results`; EM=0.64 (95% bootstrap CI 0.54–0.73), Token-F1=0.7803 (0.7089–0.8463), merged evidence recall=0.945, merged CER=0.90, failed=0, duplicate=0, Gold runtime access=none.
- Smoke-100 audit passed accounting and offline scoring. Full evaluation is not started yet because RAG gate requires explicit user authorization after presenting this audit.
