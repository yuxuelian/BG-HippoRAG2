#!/bin/bash
# Frozen-start ablation queue: 3 datasets x {egr-no-retrieval, egr-no-verifier, always-repair, bridgegate}
set -euo pipefail
cd /home/kaibo/DCF-RAG/jcr-dense-only
export PYTHONPATH=src LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-}
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
R=experiment/experiment_results/dense-egr
for d in hotpotqa two_wiki musique; do
  S="$R/same-evidence/snapshots/$d"; Q="$R/prepared/smoke100-20261019/$d/runtime.jsonl"; C="$R/site-manifests/smoke100-v4-20261019/$d.json"
  for arm in egr-no-retrieval egr-no-verifier always-repair bridgegate; do
    O="$R/same-evidence/frozen-$arm/$d"
    if [ -f "$O/smoke-100/manifest.json" ] && grep -q '"status": "complete"' "$O/smoke-100/manifest.json"; then continue; fi
    if [ -f "$O/smoke-100/manifest.json" ]; then rm -rf "$O/smoke-100"; fi
    [ -f "$O/smoke-1/manifest.json" ] || "$PY" experiment/experiment_script/dense-egr/frozen_controls.py --snapshot "$S" --runtime "$Q" --site-manifest "$C" --arm "$arm" --stage smoke-1 --output "$O/smoke-1"
    "$PY" experiment/experiment_script/dense-egr/frozen_controls.py --snapshot "$S" --runtime "$Q" --site-manifest "$C" --arm "$arm" --stage smoke-100 --startup "$O/smoke-1" --output "$O/smoke-100"
  done
done
echo FROZEN_QUEUE_COMPLETE
