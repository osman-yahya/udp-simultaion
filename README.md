# BLG 337E Project 1: Reliable Data Transfer over UDP

Stop-and-Wait, Go-Back-N and Selective Repeat over UDP, with a deterministic full-duplex link
emulator in between, plus scripts that compute every metric from the event logs.

| Path | What |
|---|---|
| `src/sender.c`, `src/receiver.c`, `src/emulator.c` | the three programs (C11, POSIX, standard C library only) |
| `src/common/proto.[ch]` | packet codec, CRC-32, sequence-number rules, RFC 6298 RTO |
| `src/common/util.[ch]` | clock, logging, splitmix64 PRNG, sockets |
| `docs/PROTOCOL.md` | protocol specification (packet format, rules, derivations, state machines) |
| `docs/LOGFORMAT.md` | every log event and field |
| `docs/fsm/*.dot` | state-machine diagrams (Graphviz) |
| `docs/explainer.html` | animated one-page explanation of the project |
| `scenarios/` | baseline, rule test, Experiment 5 scenario files |
| `scripts/run_one.sh` | one complete run → `runs/<exp>/<name>/` |
| `experiments/exp1.sh … exp5.sh`, `scripts/run_all.sh` | the assignment's experiments |
| `analysis/metrics.py`, `analysis/aggregate.py` | metrics per run, one CSV per experiment |
| `helper/` | quick scenario playground for testing and the demo |
| `tests/` | unit tests and end-to-end tests (`make test`) |
| `data/testfile.bin` | the 262 144-byte test file (regenerate with `scripts/gen_testfile.py`) |

## Build

```sh
make            # bin/sender bin/receiver bin/emulator   (gcc -std=c11 -Wall -Wextra -Werror -pedantic)
make test       # unit tests + end-to-end tests (~1-2 min)
```

Requirements: Linux (or macOS for development), a C11 compiler, Python 3 (standard library only).

## Quick start

```sh
make
scripts/run_one.sh --dir runs/demo/sr --arq sr --window 16                  # baseline SR
scripts/run_one.sh --dir runs/demo/gbn --arq gbn --window 8 --set loss_data=0.05
python3 analysis/metrics.py runs/demo/sr --print
```

or the helper: `helper/try.sh sr 16 loss=0.05` (see `helper/README.md`).

Manual start (three terminals; start the receiver and emulator first):

```sh
bin/receiver --port 7000 --out received.bin --arq sr --window 16 --k 7 --log receiver.log
bin/emulator --scenario scenarios/baseline.txt --log emulator.log           # Ctrl-C to stop
bin/sender   --file data/testfile.bin --emu 127.0.0.1:6000 --arq sr --window 16 --k 7 --log sender.log
```

## Command-line options

Every program prints its options and defaults with `--help`.

### sender

| Option | Default | Meaning |
|---|---|---|
| `--file PATH` | (required) | file to send |
| `--log PATH` | (required) | event log |
| `--emu HOST:PORT` | `127.0.0.1:6000` | emulator address |
| `--bind-port N` | `0` | local port (0 = ephemeral) |
| `--arq sw\|gbn\|sr` | `sr` | ARQ protocol |
| `--window W` | `16` | window size, 1 … 2^k (forced to 1 for `sw`); a warning is printed above the safe limit, but it is not clamped |
| `--k K` | `7` | sequence-number bits, 3 … 8 |
| `--payload N` | `1024` | maximum payload bytes per DATA packet (1 … 65497) |
| `--rto-init MS` | `1000` | initial RTO (handshake and first window) |
| `--rto-min MS` | `200` | RTO lower bound |
| `--rto-max MS` | `60000` | RTO upper bound |
| `--max-retries N` | `50` | consecutive timeouts of one packet before `FAIL` |
| `--backoff-reset 0\|1` | `0` | 1: an ACK advancing `base` cancels the timeout backoff (see PROTOCOL §5) |
| `--run-id STR` | | written to the log header |

### receiver

| Option | Default | Meaning |
|---|---|---|
| `--out PATH` | (required) | where the received file is written |
| `--log PATH` | (required) | event log |
| `--port N` | `7000` | UDP port |
| `--arq`, `--window`, `--k`, `--payload` | `sr`, `16`, `7`, `1024` | must match the sender (checked at START) |
| `--linger-ms MS` | `3000` | after completion, exit after this long without traffic |
| `--idle-timeout-ms MS` | `60000` | before completion, give up after this long without traffic |
| `--run-id STR` | | written to the log header |

### emulator

| Option | Default | Meaning |
|---|---|---|
| `--scenario PATH` | (required) | scenario file |
| `--log PATH` | (required) | event log |
| `--seed N` | scenario `seed` | overrides the seed |
| `--set key=value` | | override any scenario key; repeatable, applied in order after the file |
| `--sender-port N` | `6000` | socket A: the sender sends here |
| `--receiver-port N` | `6001` | socket B: DATA leaves from here, ACKs arrive here |
| `--receiver HOST:PORT` | `127.0.0.1:7000` | receiver address |
| `--run-dir DIR` | | also write `DIR/effective_scenario.txt` |
| `--idle-exit-ms N` | `0` (never) | exit after N ms with no traffic and nothing pending |
| `--spin-us N` | `200` Linux / `5000` macOS | busy-wait the last N µs before a delivery for timing accuracy |
| `--run-id STR` | | written to the log header |

The emulator stops cleanly on SIGINT/SIGTERM.

## Scenario files

Text, `key = value`, `#` starts a comment. Later lines (and `--set`) override earlier ones.

| Key | Default | Meaning |
|---|---|---|
| `rate_bps` | 1000000 | link rate, both directions (bit/s; 0 = infinite) |
| `rate_fwd_bps`, `rate_rev_bps` | | per direction |
| `delay_ms` | 20 | propagation delay, both directions |
| `delay_fwd_ms`, `delay_rev_ms` | | per direction |
| `jitter_ms` | 0 | uniform jitter ±j, both directions (never reorders) |
| `jitter_fwd_ms`, `jitter_rev_ms` | | per direction |
| `queue_cap` | 128 | FIFO capacity per direction, packets |
| `loss_data` | 0 | DATA loss probability |
| `loss_ack` | 0 | ACK loss probability |
| `corrupt` | 0 | probability of flipping one random bit (all types, both directions) |
| `duplicate` | 0 | probability of delivering a packet twice |
| `reorder` | 0 | probability of holding a packet until after the next one |
| `reorder_hold_max_ms` | 100 | a held packet is released after this long anyway |
| `seed` | 1 | PRNG seed (`--seed` overrides) |

### Per-packet rules

```
rule <action> <type> <selector> [ms=<extra delay>]
  action:   drop | delay | corrupt | duplicate
  type:     data | ack | start | start_ack | any
  selector: idx=N | idx=A-B   the N-th datagram of that type the emulator receives
                              (0-based, retransmissions included; = `tidx` in the emulator log)
            seq=S [occ=N]     wire number S, N-th occurrence of it (1-based, default 1)
```

Examples (`scenarios/test_rules.txt`):

```
rule drop    data idx=12                # drop the 12th DATA datagram
rule delay   ack  seq=30 occ=1 ms=200   # first ACK numbered 30 arrives 200 ms late
rule drop    ack  idx=100-104           # lose a burst of 5 ACKs
```

A matching rule replaces the probabilistic stages (loss, corruption, duplication, reordering) for
that datagram; the first matching rule wins.

## Reproducing the experiments

```sh
scripts/run_all.sh                  # all of them, sequentially
experiments/exp2.sh                 # one experiment
REPS=5 experiments/exp2.sh          # repeat probabilistic runs with seeds 1..5
BACKOFF_RESET=1 experiments/exp2.sh # sender with --backoff-reset 1
PORT_BASE=7100 experiments/exp1.sh  # different ports (to run experiments side by side)
```

| Script | Runs |
|---|---|
| `exp1.sh` | SW baseline; GBN and SR with W = 1, 2, 4, 8, 16, 32 |
| `exp2.sh` | SW, GBN (W=16), SR (W=16) with `loss_data` = 0, 0.05, 0.10 |
| `exp3.sh` | delay 20/50/100/200 ms, jitter = 10 % of delay; SW, SR W=16, SR W=64 |
| `exp4.sh` | `corrupt`, `reorder`, `duplicate`, `loss_ack` = 0.05; SW, GBN, SR |
| `exp5.sh` | SR k=3 (W 1…5), GBN k=3 (W 1…8), SR k=4 (W 1…9), GBN k=4 (W 1…16) under `scenarios/exp5/*.txt`; each failing case twice |

`scripts/run_one.sh --help` lists its options: everything above plus `--linger-ms` /
`--idle-timeout-ms` for the receiver, `--timeout SEC` (watchdog), and the environment variables
`PORT_BASE`, `BACKOFF_RESET`, `SPIN_US`.

Every run directory records its exact parameters (`params.txt`), the effective scenario and seed
(`effective_scenario.txt`), and all three logs, so any run can be repeated by hand.

## Output layout

```
runs/<experiment>/<run>/
  params.txt               exact command lines of the three programs
  effective_scenario.txt   scenario after overrides (incl. seed and rules)
  sender.log receiver.log emulator.log
  received.bin             file written by the receiver
  result.txt               exit codes, both SHA-256 hashes, integrity=yes|no
  summary.json             all metrics (analysis/metrics.py)
  rtt.csv                  RTT samples, SRTT, RTTVAR, RTO over time (+ TIMEOUT rows)
runs/<experiment>/<experiment>_summary.csv   one row per run (analysis/aggregate.py)
```

## Metrics (as computed by `analysis/metrics.py`)

| Metric | Definition |
|---|---|
| completion time | t(first sender `ACK_RECV` with `base == total`) − t(first sender `SEND`) |
| goodput | file bytes × 8 / completion time (bit/s) |
| retransmission overhead | Σ bytes of `RETX` / Σ bytes of (`SEND` + `RETX`), DATA datagrams only |
| link utilization | Σ (tx_end − tx_start) of emulator `SCHED`, `dir=fwd`, `type=DATA`, `retx=0`, `copy=0`, divided by completion time |
| integrity | SHA-256(original) == SHA-256(received.bin) |
| RTT / RTO | `rtt.csv` from the sender's `RTT` and `TIMEOUT` lines |
| `retx_already_received` | retransmissions of a packet the receiver had already accepted (spurious) |
| `retx_prev_copy_intact` | retransmissions whose previous copy the emulator neither dropped nor corrupted |

plus timeouts, emulator drops by reason, corruptions detected at receiver and sender,
duplicates seen at the receiver, etc.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | usage or configuration error (including `CONFIG_MISMATCH` at the receiver) |
| 2 | transfer failed (max retries, idle timeout, signal) |
