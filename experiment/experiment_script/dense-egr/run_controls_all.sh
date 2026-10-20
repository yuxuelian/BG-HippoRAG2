#!/bin/bash
# Serial control + sensitivity Smoke-100 arms on every dataset; stops on first failure.
set -euo pipefail
cd /home/kaibo/DCF-RAG/jcr-dense-only
export PYTHONPATH=src
export LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-}
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
run(){ $PY experiment/experiment_script/dense-egr/runtime.py --manifest "experiment/experiment_results/dense-egr/site-manifests/$1/$2.json" --arm "$3" --stage "$4" --run-id "$1"; }
for d in "${@:-two_wiki musique}"; do
  for arm in full-chain egr-no-retrieval; do
    [ -f "experiment/experiment_results/dense-egr/ctl-v1/$d/$arm/smoke-100/run-manifest.json" ] || { run ctl-v1 "$d" "$arm" smoke-1; run ctl-v1 "$d" "$arm" smoke-100; }
  done
  for spec in sens-k1-v1 sens-k5-v1 sens-b1-v1 sens-b3-v1; do
    [ -f "experiment/experiment_results/dense-egr/$spec/$d/egr/smoke-100/run-manifest.json" ] || { run "$spec" "$d" egr smoke-1; run "$spec" "$d" egr smoke-100; }
  done
done
echo ALL_DATASET_CONTROLS_COMPLETE
