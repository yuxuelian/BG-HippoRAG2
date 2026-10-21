#!/usr/bin/env bash
# Same serial supplementary protocol for musique and two_wiki.
set -euo pipefail
cd "$(dirname "$0")/../../.."
DS=${1:?dataset required}
[[ "$DS" == musique || "$DS" == two_wiki ]]
export PYTHONPATH=src LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-} DEGR_INSTRUMENT=1
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
S=experiment2/experiment_script/dense-egr
O=experiment2/experiment_results/dense-egr
R=$DS-deepseek-full1000-v1
M=$O/site-manifests/$R/$DS.json
for variant in k1 k5 b1 b3; do
 "$PY" "$S/runtime.py" --manifest "$O/site-manifests/$R/$DS-$variant.json" --arm egr --stage full --direct-full --approval "$O/$R/approval.json" --run-id "$DS-deepseek-full1000-$variant-v1"
 "$PY" "$S/score_generic.py" --run "$O/$DS-deepseek-full1000-$variant-v1/$DS/egr/full" --gold "experiment2/shared/00_1000_query/$DS.official_gold_evidence.jsonl" --name "$DS-deepseek-full1000-$variant-v1" --count 1000
done
"$PY" "$S/same_evidence.py" snapshot --baseline "$O/$R/$DS/native5/full" --runtime "$O/$R/prepared/runtime.jsonl" --output "$O/$R/frozen-snapshot"
"$PY" "$S/same_evidence.py" run --snapshot "$O/$R/frozen-snapshot" --runtime "$O/$R/prepared/runtime.jsonl" --site-manifest "$M" --output "$O/$R/frozen-egr" --stage full --approval "$O/$R/approval.json" --max-qa-calls 30000 --max-retrieval-calls 30000
"$PY" "$S/score_same_evidence.py" --run "$O/$R/frozen-egr" --snapshot "$O/$R/frozen-snapshot" --runtime "$O/$R/prepared/runtime.jsonl" --gold "experiment2/shared/00_1000_query/$DS.official_gold_evidence.jsonl" --output "$O/$R/frozen-scores.json"
"$PY" "$S/coverage_probe.py" --manifest "$M" --name "$R" --topk 10
