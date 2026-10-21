#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH=src LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-} DEGR_INSTRUMENT=1
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
S=experiment2/experiment_script/dense-egr
O=experiment2/experiment_results/dense-egr
DS=${1:-musique}
[[ "$DS" == musique || "$DS" == two_wiki ]]
R=$DS-deepseek-full1000-v1
for arm in native5 dense egr dense-egr full-chain egr-no-retrieval; do
 "$PY" "$S/runtime.py" --manifest "$O/site-manifests/$R/$DS.json" --arm "$arm" --stage full --direct-full --approval "$O/$R/approval.json" --run-id "$R"
 "$PY" "$S/score_generic.py" --run "$O/$R/$DS/$arm/full" --gold experiment2/shared/00_1000_query/$DS.official_gold_evidence.jsonl --name "$R" --count 1000
done
