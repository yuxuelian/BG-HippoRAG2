#!/bin/bash
# Serial HotpotQA control and sensitivity Smoke-100 arms; stops on first failure.
set -euo pipefail
cd /home/kaibo/DCF-RAG/jcr-dense-only
export PYTHONPATH=src
export LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-}
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
run(){ $PY experiment/experiment_script/dense-egr/runtime.py --manifest "experiment/experiment_results/dense-egr/site-manifests/$1/hotpotqa.json" --arm "$2" --stage "$3" --run-id "$1"; }
for arm in full-chain egr-no-retrieval; do
  run ctl-v1 "$arm" smoke-1; run ctl-v1 "$arm" smoke-100
done
for spec in sens-k1-v1 sens-k5-v1 sens-b1-v1 sens-b3-v1; do
  run "$spec" egr smoke-1; run "$spec" egr smoke-100
done
echo ALL_CONTROLS_COMPLETE
