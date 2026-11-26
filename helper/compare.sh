#!/usr/bin/env bash
# Run the same scenario with SW, GBN and SR and print one comparison table.
#
# usage: helper/compare.sh [W] [same options as try.sh, except name/timeline]
#   helper/compare.sh 16 loss=0.05
#   helper/compare.sh 8 preset=chaos seed=2
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
W=16
if [ $# -gt 0 ] && [[ "$1" =~ ^[0-9]+$ ]]; then W="$1"; shift; fi
STAMP="$(date +%H%M%S)"
DIRS=()
for ARQ in sw gbn sr; do
  "$HERE/try.sh" "$ARQ" "$W" "$@" "name=cmp_${STAMP}_$ARQ" > /dev/null
  DIRS+=("$(dirname "$HERE")/runs/helper/cmp_${STAMP}_$ARQ")
done
python3 "$HERE/show.py" --table "${DIRS[@]}"
