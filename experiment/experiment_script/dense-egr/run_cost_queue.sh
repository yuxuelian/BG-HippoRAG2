#!/bin/bash
# Instrumented four-arm cost run: Native5 / Dense / EGR / BridgeGate, 3 datasets, fixed 100 questions.
set -euo pipefail
cd /home/kaibo/DCF-RAG/jcr-dense-only
export PYTHONPATH=src LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-}
export DEGR_INSTRUMENT=1
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
R=experiment/experiment_results/dense-egr
RUN=smoke100-cost-v1
for d in hotpotqa two_wiki musique; do
  C="$R/site-manifests/$RUN/$d.json"
  for arm in native5 egr dense dense-egr; do
    O="$R/$RUN/$d/$arm"
    [ -f "$O/smoke-100/run-manifest.json" ] && continue
    [ -f "$O/smoke-1/run-manifest.json" ] || "$PY" experiment/experiment_script/dense-egr/runtime.py --manifest "$C" --arm "$arm" --stage smoke-1 --run-id "$RUN"
    "$PY" experiment/experiment_script/dense-egr/runtime.py --manifest "$C" --arm "$arm" --stage smoke-100 --run-id "$RUN"
  done
done
echo COST_QUEUE_COMPLETE
