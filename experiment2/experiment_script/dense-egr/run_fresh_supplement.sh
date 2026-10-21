#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH=src LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-} DEGR_INSTRUMENT=1
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
S=experiment2/experiment_script/dense-egr
O=experiment2/experiment_results/dense-egr
R=$O/full1000-fresh-v1
for variant in k1 k5 b1 b3; do
 "$PY" "$S/runtime.py" --manifest "$O/site-manifests/full1000-fresh-v1/hotpotqa-$variant.json" --arm egr --stage full --direct-full --approval "$R/approval.json" --run-id "full1000-fresh-$variant-v1"
 "$PY" "$S/score_generic.py" --run "$O/full1000-fresh-$variant-v1/hotpotqa/egr/full" --gold experiment2/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl --name "full1000-fresh-$variant-v1" --count 1000
done
"$PY" "$S/same_evidence.py" run --snapshot "$R/frozen-snapshot" --runtime "$R/prepared/runtime.jsonl" --site-manifest "$O/site-manifests/full1000-fresh-v1/hotpotqa.json" --output "$R/frozen-egr" --stage full --approval "$R/approval.json" --max-qa-calls 20000 --max-retrieval-calls 20000
"$PY" "$S/coverage_probe.py" --manifest "$O/site-manifests/full1000-fresh-v1/hotpotqa.json" --name full1000-fresh-v1 --topk 10
