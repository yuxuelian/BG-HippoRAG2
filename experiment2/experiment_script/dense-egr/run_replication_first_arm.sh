#!/usr/bin/env bash
# Operator authorized smoke-1 -> full, skipping smoke-100, for every arm.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
PY="${PYTHON:-/home/kaibo/miniconda3/envs/hippo-rag/bin/python}"
RUN=seed42-replication-v1
O="$ROOT/experiment2/experiment_results/dense-egr"
for ds in hotpotqa two_wiki musique; do
 M="$O/site-manifests/$RUN/$ds.json"
 for stage in smoke-1 full; do
  echo "=== $ds dense-egr $stage $(date -Is) ==="
  if [[ "$stage" == full ]]; then
   "$PY" "$HERE/runtime.py" --manifest "$M" --arm dense-egr --stage full --run-id "$RUN" --direct-full --approval "$O/$RUN/prepared/$ds/approval.json"
  else
   "$PY" "$HERE/runtime.py" --manifest "$M" --arm dense-egr --stage smoke-1 --run-id "$RUN"
  fi
 done
 "$PY" "$HERE/score_generic.py" --run "$O/$RUN/$ds/dense-egr/full" --gold "$ROOT/experiment2/shared/00_1000_query/$ds.official_gold_evidence.jsonl" --name "$RUN" --count 1000
 echo "=== $ds complete $(date -Is) ==="
done
