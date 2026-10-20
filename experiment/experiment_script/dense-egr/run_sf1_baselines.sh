#!/usr/bin/env bash
# Serial SF1 evaluation for the three manuscript baselines.
# 9 arms: 3 baselines x 3 datasets, strictly serial, 2 concurrent judge calls per arm.
set -uo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH=src
export LD_LIBRARY_PATH=/home/kaibo/miniconda3/envs/hippo-rag/lib:${LD_LIBRARY_PATH:-}
PY=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
SCRIPT=experiment/experiment_script/dense-egr/sf1_baselines.py
LOG=experiment/experiment_results/sf1-baselines/driver.log
mkdir -p experiment/experiment_results/sf1-baselines
for baseline in HippoRAG CatRAG PropRAG; do
  for dataset in hotpotqa two_wiki musique; do
    echo "[$(date +%T)] start $baseline/$dataset" >>"$LOG"
    "$PY" "$SCRIPT" --baseline "$baseline" --dataset "$dataset" \
      --workers 2 --execute --approved-new-calls 2000 >>"$LOG" 2>&1
    status=$?
    echo "[$(date +%T)] end   $baseline/$dataset exit=$status" >>"$LOG"
    if [ "$status" -ne 0 ]; then
      echo "ABORT: $baseline/$dataset failed" >>"$LOG"
      exit "$status"
    fi
  done
done
echo "[$(date +%T)] all 9 arms complete" >>"$LOG"
"$PY" - "$LOG" <<'PY' >>"$LOG" 2>&1
import json, sys
from pathlib import Path
root = Path('experiment/experiment_results/sf1-baselines')
rows = []
for b in ('HippoRAG', 'CatRAG', 'PropRAG'):
    for d in ('hotpotqa', 'two_wiki', 'musique'):
        s = json.loads((root / b / d / 'summary.json').read_text())
        rows.append({'baseline': b, 'dataset': d, 'em': s['em'], 'sf1': s['sf1'],
                     'em0_n': s['em0_n'], 'em0_semantic_mean': s['em0_semantic_mean'],
                     'judge_calls': s['judge_calls'], 'gold_conflicts': len(s['gold_conflicts'])})
(root / 'aggregate.json').write_text(json.dumps({'rows': rows}, indent=2) + '\n')
print(json.dumps({'aggregate': str(root / 'aggregate.json'), 'rows': rows}, indent=2))
PY
