#!/usr/bin/env bash
# Experiment 3: propagation delay 20, 50, 100, 200 ms with jitter = 10 % of the delay.
# SW, and SR with W = 16 and 64 (k = 7 allows SR windows up to 64). GBN is not run.
EXP=exp3
source "$(dirname "$0")/common.sh"
for s in $SEEDS; do
  for D in 20 50 100 200; do
    J=$(awk "BEGIN{print $D/10}")
    run sw_d${D}_s$s     --arq sw --window 1  --seed $s --set delay_ms=$D --set jitter_ms=$J
    run sr_w16_d${D}_s$s --arq sr --window 16 --seed $s --set delay_ms=$D --set jitter_ms=$J
    run sr_w64_d${D}_s$s --arq sr --window 64 --seed $s --set delay_ms=$D --set jitter_ms=$J
  done
done
aggregate
