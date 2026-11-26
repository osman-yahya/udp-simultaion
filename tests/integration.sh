#!/usr/bin/env bash
# End-to-end tests through the emulator (small file, so the whole suite takes ~1 minute).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
export PORT_BASE="${PORT_BASE:-9000}"
pass=0; fail=0
ok()  { echo "  PASS  $1"; pass=$((pass + 1)); }
bad() { echo "  FAIL  $1"; fail=$((fail + 1)); }
kv()  { grep "^$2=" "$1/result.txt" | cut -d= -f2; }

head -c 65536 "$ROOT/data/testfile.bin" > "$T/small.bin"     # 64 packets
printf 'x%.0s' $(seq 1 1500) > "$T/odd.bin"                    # 1500 B: last packet partial
: > "$T/empty.bin"

expect_ok() {   # name, run_one args...
  local name="$1"; shift
  if "$ROOT/scripts/run_one.sh" --dir "$T/$name" --file "$T/small.bin" "$@" > /dev/null; then ok "$name"
  else bad "$name ($(tr '\n' ' ' < "$T/$name/result.txt"))"; fi
}

echo "integration tests:"
expect_ok sr_baseline       --arq sr  --window 16
expect_ok gbn_baseline      --arq gbn --window 8
expect_ok sw_baseline       --arq sw
expect_ok sr_lossy          --arq sr  --window 8  --set loss_data=0.1 --set loss_ack=0.1 --set corrupt=0.05
expect_ok gbn_lossy         --arq gbn --window 8  --set loss_data=0.05 --set corrupt=0.05 --backoff-reset 0
expect_ok sw_dup_reorder    --arq sw  --set duplicate=0.2 --set reorder=0.2
expect_ok sr_dup_reorder    --arq sr  --window 8  --set duplicate=0.2 --set reorder=0.2 --set jitter_ms=5
expect_ok gbn_k3_w7         --arq gbn --k 3 --window 7 --set loss_ack=0.1
expect_ok sr_k3_w4          --arq sr  --k 3 --window 4 --set loss_data=0.1
expect_ok sr_rules          --arq sr  --scenario "$ROOT/scenarios/test_rules.txt"
expect_ok sr_payload_500    --arq sr  --payload 500 --set corrupt=0.05

if "$ROOT/scripts/run_one.sh" --dir "$T/odd" --file "$T/odd.bin" --arq gbn --window 4 >/dev/null; then ok "partial last packet"; else bad "partial last packet"; fi
if "$ROOT/scripts/run_one.sh" --dir "$T/empty" --file "$T/empty.bin" --arq sr >/dev/null; then ok "empty file"; else bad "empty file"; fi

# determinism: same scenario + seed -> identical emulator decisions
for r in a b; do
  "$ROOT/scripts/run_one.sh" --dir "$T/det_$r" --file "$T/small.bin" --arq sr --window 8 --seed 7 \
    --set loss_data=0.1 --set corrupt=0.05 --set duplicate=0.05 --set reorder=0.05 --set jitter_ms=3 >/dev/null
  grep -E ',(DROP|CORRUPT|DUP|HOLD),' "$T/det_$r/emulator.log" | cut -d, -f3-6,10 | sed 's/;until=.*//' > "$T/dec_$r"
done
if cmp -s "$T/dec_a" "$T/dec_b" && [ -s "$T/dec_a" ]; then ok "determinism ($(wc -l < "$T/dec_a" | tr -d ' ') decisions identical)"; else bad "determinism"; fi

# sequence-number limit: SR k=3 W=5 must fail (hash mismatch, no hang), twice with the same hash
printf 'rate_bps=1000000\ndelay_ms=20\nrule drop ack idx=20-24\n' > "$T/x5.txt"
"$ROOT/scripts/run_one.sh" --dir "$T/x5a" --file "$T/small.bin" --arq sr --k 3 --window 5 --scenario "$T/x5.txt" >/dev/null
"$ROOT/scripts/run_one.sh" --dir "$T/x5b" --file "$T/small.bin" --arq sr --k 3 --window 5 --scenario "$T/x5.txt" >/dev/null
if [ "$(kv "$T/x5a" integrity)" = no ] && [ "$(kv "$T/x5a" sender_exit)" = 0 ] && \
   [ "$(kv "$T/x5a" sha256_received)" = "$(kv "$T/x5b" sha256_received)" ]; then ok "SR k=3 W=5 fails deterministically"
else bad "SR k=3 W=5 failure"; fi
"$ROOT/scripts/run_one.sh" --dir "$T/x4" --file "$T/small.bin" --arq sr --k 3 --window 4 --scenario "$T/x5.txt" >/dev/null \
  && ok "SR k=3 W=4 survives the same ACK burst" || bad "SR k=3 W=4"

# config mismatch: receiver exits 1, no hang
"$ROOT/bin/receiver" --port $((PORT_BASE + 1000)) --out "$T/cm.bin" --arq gbn --log "$T/cm_r.log" & RP=$!
"$ROOT/bin/emulator" --scenario "$ROOT/scenarios/baseline.txt" --sender-port $PORT_BASE --receiver-port $((PORT_BASE + 1)) \
  --receiver 127.0.0.1:$((PORT_BASE + 1000)) --log "$T/cm_e.log" & EP=$!
sleep 0.2
"$ROOT/bin/sender" --file "$T/small.bin" --emu 127.0.0.1:$PORT_BASE --arq sr --max-retries 3 --rto-init 200 --log "$T/cm_s.log" 2>/dev/null
wait $RP; RC=$?
kill $EP; wait $EP 2>/dev/null
[ "$RC" = 1 ] && grep -q CONFIG_MISMATCH "$T/cm_r.log" && ok "config mismatch -> receiver exit 1" || bad "config mismatch (rc=$RC)"

# bad arguments -> exit 1
"$ROOT/bin/sender" --file x --log y --k 9 2>/dev/null; [ $? = 1 ] && ok "k=9 rejected" || bad "k=9 accepted"

echo "integration: $pass passed, $fail failed"
[ "$fail" = 0 ]
