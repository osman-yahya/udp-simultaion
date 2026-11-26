#!/usr/bin/env bash
# Run every experiment (1-5) sequentially, then print the per-experiment CSV paths.
# Same environment variables as experiments/common.sh (REPS, BACKOFF_RESET, PORT_BASE, RUNS_DIR).
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"
for e in 1 2 3 4 5; do
  echo "=== Experiment $e ==="
  "$HERE/experiments/exp$e.sh"
done
ls "${RUNS_DIR:-$HERE/runs}"/exp*/exp*_summary.csv
