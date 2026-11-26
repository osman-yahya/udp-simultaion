#!/usr/bin/env bash
# Experiment 1: ideal network. SW at baseline; GBN and SR with W = 1, 2, 4, 8, 16, 32.
EXP=exp1
source "$(dirname "$0")/common.sh"
run sw_w1 --arq sw --window 1 --seed 1
for W in 1 2 4 8 16 32; do
  run gbn_w$W --arq gbn --window $W --seed 1
  run sr_w$W  --arq sr  --window $W --seed 1
done
aggregate
