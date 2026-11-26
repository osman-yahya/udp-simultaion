# Shared helpers for experiments/exp*.sh (sourced, not executed).
#   REPS=N           repetitions with seeds 1..N for probabilistic experiments   [1]
#   BACKOFF_RESET=1  pass --backoff-reset 1 to the sender                       [0]
#   PORT_BASE=P      emulator/receiver ports (see scripts/run_one.sh)            [6000]
#   RUNS_DIR=DIR     where run directories go                                     [runs]
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNS="${RUNS_DIR:-$ROOT/runs}"
REPS="${REPS:-1}"
export BACKOFF_RESET="${BACKOFF_RESET:-0}"
SEEDS="$(seq 1 "$REPS")"
make -C "$ROOT" -s all data/testfile.bin >/dev/null || exit 1

# run NAME [run_one.sh options...]  -> runs/$EXP/NAME
run() {
  local name="$1"; shift
  "$ROOT/scripts/run_one.sh" --dir "$RUNS/$EXP/$name" "$@" || true
}

aggregate() {
  python3 "$ROOT/analysis/aggregate.py" "$RUNS/$EXP"
}
