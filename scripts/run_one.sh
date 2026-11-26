#!/usr/bin/env bash
# Run one transfer through the emulator and collect everything into a run directory.
#
# usage: scripts/run_one.sh --dir RUN_DIR [--arq sr] [--window 16] [--k 7] [--payload 1024]
#                           [--scenario scenarios/baseline.txt] [--seed N] [--set key=value]...
#                           [--file data/testfile.bin] [--rto-init MS] [--rto-min MS] [--rto-max MS]
#                           [--max-retries N] [--backoff-reset 0|1] [--timeout SEC]
#                           [--linger-ms MS] [--idle-timeout-ms MS]     (receiver)
# env: BACKOFF_RESET (default 1) is passed to the sender as --backoff-reset;
#      IDLE_TIMEOUT_MS (default 150000) to the receiver as --idle-timeout-ms.
#      SPIN_US (optional) is passed to the emulator as --spin-us (raise it if OUT late_us is high).
#      PORT_BASE (default 6000): emulator ports PORT_BASE / PORT_BASE+1, receiver PORT_BASE+1000
#      so several runs can execute in parallel with different PORT_BASE values.
# Produces RUN_DIR/{sender,receiver,emulator}.log effective_scenario.txt params.txt received.bin
#                  result.txt summary.json rtt.csv
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/bin"

DIR=""; ARQ=sr; W=16; K=7; PAYLOAD=1024; SCEN="$ROOT/scenarios/baseline.txt"; SEED=""
FILE="$ROOT/data/testfile.bin"; RTO_INIT=1000; RTO_MIN=200; RTO_MAX=60000; MAX_RETRIES=50
TIMEOUT=900; LINGER=3000; IDLE="${IDLE_TIMEOUT_MS:-150000}"; SETS=(); BACKOFF_RESET="${BACKOFF_RESET:-1}"
while [ $# -gt 0 ]; do
  case "$1" in
    --dir) DIR="$2"; shift 2;;
    --arq) ARQ="$2"; shift 2;;
    --window) W="$2"; shift 2;;
    --k) K="$2"; shift 2;;
    --payload) PAYLOAD="$2"; shift 2;;
    --scenario) SCEN="$2"; shift 2;;
    --seed) SEED="$2"; shift 2;;
    --set) SETS+=("$2"); shift 2;;
    --file) FILE="$2"; shift 2;;
    --rto-init) RTO_INIT="$2"; shift 2;;
    --rto-min) RTO_MIN="$2"; shift 2;;
    --rto-max) RTO_MAX="$2"; shift 2;;
    --max-retries) MAX_RETRIES="$2"; shift 2;;
    --backoff-reset) BACKOFF_RESET="$2"; shift 2;;
    --timeout) TIMEOUT="$2"; shift 2;;
    --linger-ms) LINGER="$2"; shift 2;;
    --idle-timeout-ms) IDLE="$2"; shift 2;;
    -h|--help) sed -n '2,16p' "$0"; exit 0;;
    *) echo "run_one.sh: unknown option $1" >&2; exit 1;;
  esac
done
[ -n "$DIR" ] || { echo "run_one.sh: --dir is required" >&2; exit 1; }
[ -x "$BIN/sender" ] || make -C "$ROOT" -s all || exit 1

PB="${PORT_BASE:-6000}"
EPORT=$PB; EPORT_R=$((PB + 1)); RPORT=$((PB + 1000))
mkdir -p "$DIR"
DIR="$(cd "$DIR" && pwd)"
rm -f "$DIR"/*.log "$DIR"/received.bin "$DIR"/result.txt "$DIR"/summary.json "$DIR"/rtt.csv
RUN_ID="$(basename "$(dirname "$DIR")")/$(basename "$DIR")"

EMU_ARGS=(--scenario "$SCEN" --sender-port "$EPORT" --receiver-port "$EPORT_R"
          --receiver "127.0.0.1:$RPORT" --log "$DIR/emulator.log" --run-dir "$DIR"
          --idle-exit-ms 120000 --run-id "$RUN_ID")
[ -n "$SEED" ] && EMU_ARGS+=(--seed "$SEED")
[ -n "${SPIN_US:-}" ] && EMU_ARGS+=(--spin-us "$SPIN_US")
for s in ${SETS[@]+"${SETS[@]}"}; do EMU_ARGS+=(--set "$s"); done
RCV_ARGS=(--port "$RPORT" --out "$DIR/received.bin" --arq "$ARQ" --window "$W" --k "$K"
          --payload "$PAYLOAD" --linger-ms "$LINGER" --idle-timeout-ms "$IDLE"
          --log "$DIR/receiver.log" --run-id "$RUN_ID")
SND_ARGS=(--file "$FILE" --emu "127.0.0.1:$EPORT" --arq "$ARQ" --window "$W" --k "$K"
          --payload "$PAYLOAD" --rto-init "$RTO_INIT" --rto-min "$RTO_MIN" --rto-max "$RTO_MAX"
          --max-retries "$MAX_RETRIES" --backoff-reset "$BACKOFF_RESET" --log "$DIR/sender.log" --run-id "$RUN_ID")

{
  echo "run_id=$RUN_ID"
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "file=$FILE"
  echo "scenario=$SCEN"
  echo "seed=${SEED:-<from scenario>}"
  echo "sets=${SETS[*]+"${SETS[*]}"}"
  echo "emulator ${EMU_ARGS[*]}"
  echo "receiver ${RCV_ARGS[*]}"
  echo "sender ${SND_ARGS[*]}"
} > "$DIR/params.txt"

EPID=""; RPID=""; SPID=""
cleanup() {
  for p in $SPID $RPID $EPID; do kill -TERM "$p" 2>/dev/null; done
  sleep 0.1
  for p in $SPID $RPID $EPID; do kill -KILL "$p" 2>/dev/null; done
}
trap cleanup EXIT INT TERM

"$BIN/emulator" "${EMU_ARGS[@]}" 2> "$DIR/emulator.stderr" & EPID=$!
"$BIN/receiver" "${RCV_ARGS[@]}" 2> "$DIR/receiver.stderr" & RPID=$!
sleep 0.2

"$BIN/sender" "${SND_ARGS[@]}" 2> "$DIR/sender.stderr" & SPID=$!
START=$SECONDS
while kill -0 "$SPID" 2>/dev/null; do          # watchdog without helper processes
  if [ $((SECONDS - START)) -ge "$TIMEOUT" ]; then kill -TERM "$SPID" 2>/dev/null; break; fi
  sleep 0.1
done
wait "$SPID"; SRC=$?; SPID=""

# The sender is done (or failed): end the receiver's linger and stop the emulator.
sleep 0.1
kill -TERM "$RPID" 2>/dev/null; wait "$RPID"; RRC=$?; RPID=""
kill -TERM "$EPID" 2>/dev/null; wait "$EPID"; EPID=""

sha() { if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
H1="$(sha "$FILE")"
H2="missing"; [ -f "$DIR/received.bin" ] && H2="$(sha "$DIR/received.bin")"
MATCH=no; [ "$H1" = "$H2" ] && MATCH=yes
{
  echo "sender_exit=$SRC"
  echo "receiver_exit=$RRC"
  echo "sha256_original=$H1"
  echo "sha256_received=$H2"
  echo "integrity=$MATCH"
} > "$DIR/result.txt"

python3 "$ROOT/analysis/metrics.py" "$DIR" > /dev/null || echo "run_one.sh: metrics.py failed for $DIR" >&2
printf '%-40s sender=%s integrity=%s\n' "$RUN_ID" "$SRC" "$MATCH"
[ "$SRC" = 0 ] && [ "$MATCH" = yes ]
