#!/usr/bin/env bash
# Experiment 4: corruption, reordering, duplication and ACK loss = 5 %, each with SW, GBN, SR.
EXP=exp4
source "$(dirname "$0")/common.sh"
for s in $SEEDS; do
  for IMP in corrupt reorder duplicate loss_ack; do
    run sw_${IMP}_s$s  --arq sw  --window 1  --seed $s --set $IMP=0.05
    run gbn_${IMP}_s$s --arq gbn --window 16 --seed $s --set $IMP=0.05
    run sr_${IMP}_s$s  --arq sr  --window 16 --seed $s --set $IMP=0.05
  done
done
aggregate
