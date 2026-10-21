#!/usr/bin/env bash
# Build the three Qwen3.5-9B-AWQ-4bit HippoRAG indexes into experiment/shared/02_indexs.
#
# Properties required by the experiment contract:
#   * datasets run strictly serially in one queue (one IndexG builder per dataset);
#   * each build process calls the OpenIE endpoint with 10 threads;
#   * every build is resumable: completed OpenIE batches, embeddings and graph
#     state are checkpointed, so re-running this script only performs missing work;
#   * a dataset whose index is already sealed is skipped, never rebuilt.
#
# Usage:
#   bash run_index_build_queue.sh                # all three datasets, serially
#   bash run_index_build_queue.sh hotpotqa       # resume/re-run one dataset
#   INDEX_ROOT=/data/idx RUN_ID=my-run bash run_index_build_queue.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
cd "$REPO"

PYTHON="${PYTHON:-/home/kaibo/miniconda3/envs/hippo-rag/bin/python}"
INDEX_ROOT="${INDEX_ROOT:-$REPO/experiment2/shared/02_indexs}"
RUN_ID="${RUN_ID:-build-cost-v1}"
WORKERS="${WORKERS:-10}"
BATCH="${BATCH:-32}"
LOG_DIR="$REPO/experiment2/experiment_results/index-build-cost/index-build/logs"

export PYTHONPATH="$REPO/src${PYTHONPATH:+:$PYTHONPATH}"
mkdir -p "$LOG_DIR"

datasets=("$@")
if [ "${#datasets[@]}" -eq 0 ]; then
    datasets=(hotpotqa two_wiki musique)
fi

for dataset in "${datasets[@]}"; do
    if [ -f "$INDEX_ROOT/$dataset/SEALED.json" ]; then
        "$PYTHON" - "$HERE" "$INDEX_ROOT/$dataset" <<'PY'
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('builder', Path(sys.argv[1]) / '10_build_index_cost.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
assert m.verify_seal(Path(sys.argv[2]))['verified'], 'sealed index inventory invalid'
PY
        echo "=== skip $dataset: verified sealed at $INDEX_ROOT/$dataset ==="
        continue
    fi
    echo "=== build $dataset: $(date -Is) (workers=$WORKERS batch=$BATCH) ==="
    "$PYTHON" "$HERE/10_build_index_cost.py" \
        --dataset "$dataset" \
        --index-root "$INDEX_ROOT" \
        --run-id "$RUN_ID" \
        --corpus "$REPO/experiment2/shared/01_corpora/$dataset.txt" \
        --common-config "$REPO/experiment2/shared/common_config/common_config.yaml" \
        --openie-workers "$WORKERS" \
        --openie-batch "$BATCH" \
        2>&1 | tee -a "$LOG_DIR/$dataset.log"
    echo "=== done $dataset: $(date -Is) ==="
done

echo "=== queue complete: $(date -Is) ==="
