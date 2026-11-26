#!/usr/bin/env bash
# Experiment 5: sequence-number limits.
# For each (protocol, k) one scenario drops a block of consecutive ACKs as wide as the first
# failing window (scenarios/exp5/*.txt). Under that SAME scenario every W from 1 up to the
# failing window is run: W <= limit must deliver intact, W = limit + 1 must fail (SHA-256
# mismatch). Each failing case is run twice to show the failure is deterministic.
#   SR : W <= 2^(k-1)      GBN: W <= 2^k - 1
EXP=exp5
source "$(dirname "$0")/common.sh"
for case in "sr 3 5" "gbn 3 8" "sr 4 9" "gbn 4 16"; do
  set -- $case
  ARQ=$1; K=$2; WFAIL=$3
  for W in $(seq 1 "$WFAIL"); do
    run ${ARQ}_k${K}_w$W --arq $ARQ --k $K --window $W --scenario "$ROOT/scenarios/exp5/${ARQ}_k$K.txt"
  done
  run ${ARQ}_k${K}_w${WFAIL}_rep2 --arq $ARQ --k $K --window $WFAIL --scenario "$ROOT/scenarios/exp5/${ARQ}_k$K.txt"
done
aggregate
