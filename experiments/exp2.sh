#!/usr/bin/env bash
# Experiment 2: data packet loss 0, 5, 10 % for SW, GBN (W=16), SR (W=16).
EXP=exp2
source "$(dirname "$0")/common.sh"
for s in $SEEDS; do
  for L in 0 0.05 0.10; do
    run sw_loss${L}_s$s  --arq sw  --window 1  --seed $s --set loss_data=$L
    run gbn_loss${L}_s$s --arq gbn --window 16 --seed $s --set loss_data=$L
    run sr_loss${L}_s$s  --arq sr  --window 16 --seed $s --set loss_data=$L
  done
done
aggregate
