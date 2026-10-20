#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH=src LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-} DEGR_INSTRUMENT=1
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
S=experiment/experiment_script/dense-egr
O=experiment/experiment_results/dense-egr
R=musique-deepseek-full1000-v1
for arm in native5 dense egr dense-egr full-chain egr-no-retrieval; do
 "$PY" "$S/runtime.py" --manifest "$O/site-manifests/$R/musique.json" --arm "$arm" --stage full --direct-full --approval "$O/$R/approval.json" --run-id "$R"
 "$PY" "$S/score_generic.py" --run "$O/$R/musique/$arm/full" --gold experiment/shared/00_1000_query/musique.official_gold_evidence.jsonl --name "$R" --count 1000
done
