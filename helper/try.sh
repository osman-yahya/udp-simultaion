#!/usr/bin/env bash
# Quick scenario playground: one command -> one run -> a readable summary.
#
# usage: helper/try.sh ARQ [W] [option ...]
#   ARQ              sw | gbn | sr
#   W                window size (ignored for sw)                        [16]
# options (any order):
#   preset=NAME      scenario from helper/presets/NAME.txt               [ideal]
#   scenario=PATH    any scenario file instead of a preset
#   loss=P  ackloss=P  corrupt=P  dup=P  reorder=P                       (probabilities)
#   delay=MS  jitter=MS  rate=BPS  queue=N                               (link)
#   <scenario_key>=V any other scenario key, e.g. delay_rev_ms=80 rate_rev_bps=64000
#   k=N  payload=N  seed=N  rto_min=MS  rto_init=MS  br=0|1 (--backoff-reset, default 1)
#   file=PATH        file to send                                         [data/testfile.bin]
#   name=NAME        run directory name under runs/helper/               [auto]
#   timeline[=N]     also print the first N merged events (default 40)
# examples:
#   helper/try.sh sr 16
#   helper/try.sh gbn 8 loss=0.1 seed=3
#   helper/try.sh sr 32 preset=chaos timeline
#   helper/try.sh sr 5 k=3 preset=seqlimit_sr_k3      # sequence-number aliasing -> hash mismatch
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
[ $# -ge 1 ] || { sed -n '2,24p' "$0"; exit 1; }
case "$1" in -h|--help) sed -n '2,24p' "$0"; exit 0;; esac

ARQ="$1"; shift
W=16
if [ $# -gt 0 ] && [[ "$1" =~ ^[0-9]+$ ]]; then W="$1"; shift; fi
[ "$ARQ" = sw ] && W=1
SCEN="$HERE/presets/ideal.txt"; PRESET=ideal
ARGS=(); SETS=(); NAME=""; TL=0
for opt in "$@"; do
  k="${opt%%=*}"; v="${opt#*=}"
  case "$k" in
    preset)   SCEN="$HERE/presets/$v.txt"; PRESET="$v"
              [ -f "$SCEN" ] || { echo "no preset '$v'; available: $(ls "$HERE/presets" | sed 's/\.txt//' | tr '\n' ' ')"; exit 1; } ;;
    scenario) SCEN="$v"; PRESET="$(basename "$v" .txt)" ;;
    loss)     SETS+=(--set "loss_data=$v") ;;
    ackloss)  SETS+=(--set "loss_ack=$v") ;;
    dup)      SETS+=(--set "duplicate=$v") ;;
    delay)    SETS+=(--set "delay_ms=$v") ;;
    jitter)   SETS+=(--set "jitter_ms=$v") ;;
    rate)     SETS+=(--set "rate_bps=$v") ;;
    queue)    SETS+=(--set "queue_cap=$v") ;;
    k)        ARGS+=(--k "$v") ;;
    payload)  ARGS+=(--payload "$v") ;;
    seed)     ARGS+=(--seed "$v") ;;
    rto_min)  ARGS+=(--rto-min "$v") ;;
    rto_init) ARGS+=(--rto-init "$v") ;;
    br)       ARGS+=(--backoff-reset "$v") ;;
    file)     ARGS+=(--file "$v") ;;
    name)     NAME="$v" ;;
    timeline) TL=40; [ "$opt" != timeline ] && TL="$v" ;;
    *)        [ "$opt" = "$k" ] && { echo "bad option '$opt' (expected key=value)"; exit 1; }
              SETS+=(--set "$k=$v") ;;
  esac
done
[ -n "$NAME" ] || NAME="$(date +%H%M%S)_${ARQ}_w${W}_${PRESET}"
DIR="$ROOT/runs/helper/$NAME"

echo "▶ $ARQ W=$W preset=$PRESET ${SETS[*]+"${SETS[*]}"} ${ARGS[*]+"${ARGS[*]}"}"
"$ROOT/scripts/run_one.sh" --dir "$DIR" --arq "$ARQ" --window "$W" --scenario "$SCEN" \
  ${SETS[@]+"${SETS[@]}"} ${ARGS[@]+"${ARGS[@]}"} > /dev/null
python3 "$HERE/show.py" "$DIR"
[ "$TL" != 0 ] && python3 "$HERE/timeline.py" "$DIR" "$TL"
exit 0
