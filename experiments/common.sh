# Shared helpers for experiments/exp*.sh (sourced, not executed).
#   REPS=N           repetitions with seeds 1..N for probabilistic experiments   [1]
#   BACKOFF_RESET=0  pure RFC 6298 backoff in the sender (--backoff-reset 0)    [1]
#   PORT_BASE=P      emulator/receiver ports (see scripts/run_one.sh)            [6000]
#   RUNS_DIR=DIR     where run directories go                                     [runs]
set -u
# macOS: keep the machine awake for the whole experiment (a system sleep suspends every process
# and shows up as huge timer lateness / idle timeouts in the logs).
if [ -z "${CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  export CAFFEINATED=1
  exec caffeinate -dims bash "$0" "$@"
fi
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNS="${RUNS_DIR:-$ROOT/runs}"
REPS="${REPS:-1}"
export BACKOFF_RESET="${BACKOFF_RESET:-1}"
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
