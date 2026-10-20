#!/usr/bin/env bash
# Run the remaining SF1 baseline arms at 02:00 local time (lower model pricing).
# Cached judge results are reused, so items already judged are never re-billed.
set -uo pipefail
cd "$(dirname "$0")/../../.."
LOG=experiment/experiment_results/sf1-baselines/driver.log
mkdir -p experiment/experiment_results/sf1-baselines
target=$(date -d 'today 02:00' +%s)
now=$(date +%s)
if [ "$target" -le "$now" ]; then
  target=$(date -d 'tomorrow 02:00' +%s)
fi
echo "[$(date +%T)] scheduled: waiting $((target - now))s for $(date -d @"$target" +'%F %T')" >>"$LOG"
sleep $((target - now))
echo "[$(date +%T)] start scheduled SF1 run" >>"$LOG"
exec bash experiment/experiment_script/dense-egr/run_sf1_baselines.sh
