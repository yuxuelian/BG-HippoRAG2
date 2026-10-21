#!/usr/bin/env bash
# Authorized direct-full, serial arms, one local read-only HotpotQA index owner.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH=src
export LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-}
export DEGR_INSTRUMENT=1
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
S=experiment2/experiment_script/dense-egr
O=experiment2/experiment_results/dense-egr
M=$O/site-manifests/full1000-fresh-v1/hotpotqa.json
A=$O/full1000-fresh-v1/approval.json
for arm in native5 dense egr dense-egr full-chain egr-no-retrieval; do
  "$PY" "$S/runtime.py" --manifest "$M" --arm "$arm" --stage full --direct-full --approval "$A" --run-id full1000-fresh-v1
  "$PY" "$S/score_generic.py" --run "$O/full1000-fresh-v1/hotpotqa/$arm/full" --gold experiment2/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl --name full1000-fresh-v1 --count 1000
done
