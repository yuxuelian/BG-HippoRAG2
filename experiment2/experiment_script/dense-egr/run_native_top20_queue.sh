#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH=src LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-}
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
S=experiment2/experiment_script/dense-egr
O=experiment2/experiment_results/dense-egr
# Dataset-local processes run serially: one index owner, ten query threads.
for pair in 'musique musique-deepseek-full1000-v1' 'hotpotqa full1000-fresh-v1' 'two_wiki two_wiki-deepseek-full1000-v1'; do
 read -r ds name <<< "$pair"
 "$PY" "$S/cache_native_initial.py" --manifest "$O/site-manifests/$name/$ds.json" --workers 10
done
# Resume only missing Native10 entries, using the newly validated Top20 prefix.
"$PY" "$S/coverage_probe.py" --manifest "$O/site-manifests/musique-deepseek-full1000-v1/musique.json" --name musique-deepseek-full1000-v1 --topk 10 --workers 10
