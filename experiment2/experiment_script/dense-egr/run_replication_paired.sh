#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
PY="${PYTHON:-/home/kaibo/miniconda3/envs/hippo-rag/bin/python}"
# pyarrow loads libstdc++ before sqlite/ICU; use this environment's ABI.
export LD_LIBRARY_PATH="$(dirname "$(dirname "$PY")")/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
O="$ROOT/experiment2/experiment_results/dense-egr"
R=seed42-replication-v1
for ds in hotpotqa two_wiki musique; do
 BASE="$O/$R/$ds/native5/full"
 P="$O/$R/prepared/$ds"
 SNAP="$O/$R/paired/$ds/frozen-snapshot"
 if [[ ! -f "$SNAP/snapshot-manifest.json" ]]; then
  "$PY" "$HERE/same_evidence.py" snapshot --baseline "$BASE" --runtime "$P/runtime.jsonl" --output "$SNAP"
 fi
 for stage in smoke-1 full; do
  OUT="$O/$R/paired/$ds/$stage"
  args=()
  [[ -f "$OUT/manifest.json" ]] && args+=(--resume)
  [[ "$stage" == full ]] && args+=(--approval "$P/approval.json")
  "$PY" "$HERE/same_evidence.py" run --snapshot "$SNAP" --runtime "$P/runtime.jsonl" --site-manifest "$O/site-manifests/$R/$ds.json" --output "$OUT" --stage "$stage" --workers 10 --max-qa-calls 40000 --max-retrieval-calls 40000 "${args[@]}"
 done
 "$PY" "$HERE/score_same_evidence.py" --run "$O/$R/paired/$ds/full" --snapshot "$SNAP" --runtime "$P/runtime.jsonl" --gold "$ROOT/experiment2/shared/00_1000_query/$ds.official_gold_evidence.jsonl" --output "$O/$R/paired/$ds/frozen-scores.json"
done
