# Reliable Data Transfer over UDP

BLG 337E Project 1. Three C programs exchange UDP datagrams on 127.0.0.1:

```
sender  ──DATA──▶  emulator  ──DATA──▶  receiver
        ◀──ACK───            ◀──ACK───
```

* `sender` and `receiver` implement **Stop-and-Wait, Go-Back-N and Selective Repeat** with a CRC-32,
  sequence numbers mod 2^k and an adaptive RFC 6298 timer.
* `emulator` sits in between and imposes rate, queueing, delay, jitter, loss, corruption, duplication
  and reordering. It is deterministic for a given seed.
* Python scripts compute every metric from the event logs.

📖 **Read first:** [`docs/overview.html`](docs/overview.html) covers the problem, the approach and the results.
[`docs/explainer.html`](docs/explainer.html) is the interactive version with animations. The full
specification is in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

---

## Quick start

Requirements: Linux or macOS, a C11 compiler, Python 3 (standard library for metrics; `matplotlib` for plots).

```sh
make            # builds bin/sender, bin/receiver, bin/emulator
make test       # unit tests + end-to-end tests (~1 min)
```

**One transfer** (baseline link, Selective Repeat, W = 16):

```sh
scripts/run_one.sh --dir runs/demo/sr
```

This starts the receiver and emulator, sends `data/testfile.bin`, and stops everything again.
The output goes to `runs/demo/sr/`: three logs, `result.txt` (SHA-256 check) and `summary.json`
(all metrics). Change anything on the command line:

```sh
scripts/run_one.sh --dir runs/demo/gbn --arq gbn --window 8 --set loss_data=0.1 --seed 3
```

**Try scenarios quickly** (also good for the demo):

```sh
helper/try.sh sr 16                          # baseline, readable summary
helper/try.sh gbn 8 loss=0.1 timeline        # + sender/emulator/receiver timeline
helper/compare.sh 16 preset=chaos            # SW vs GBN vs SR on the same scenario
helper/try.sh sr 5 k=3 preset=seqlimit_sr_k3 # window too large for k=3 → SHA-256 differs
```

See [`helper/README.md`](helper/README.md) for all presets and options.

**All experiments of the assignment:**

```sh
scripts/run_all.sh                       # Experiments 1–5 → runs/expN/…  (~25 min)
experiments/exp2.sh                      # just one experiment
REPS=5 experiments/exp2.sh               # repeat the random runs with seeds 1..5
```

Each experiment writes one CSV, `runs/expN/expN_summary.csv`, with one row per run. To verify theoretical models, generate all publication plots, and rebuild the report sources:

```sh
python3 analysis/theory.py                  # compare measurements against theory
python3 analysis/plot_all.py                # write 11 plots + 6 FSM diagrams to report/figures/
python3 report/build_report.py              # regenerate report/report.html and report/report.tex
python3 report/build_protocol_spec.py       # regenerate report/protocol_spec.html and protocol_spec.tex
python3 scripts/build_overview.py           # refresh numbers in docs/overview.html
```

---

## Defaults, and why they are the defaults

Every parameter can be changed at run time. The defaults are the settings we consider best for the task.

| Setting | Default | Why |
|---|---|---|
| protocol / window / k | `sr`, 16, 7 | the assignment's baseline; SR is the most efficient under loss |
| payload | 1024 B | baseline |
| link (scenario) | 1 Mbit/s, 20 ms, queue 128 | `scenarios/baseline.txt` = assignment §3.1 |
| RTO | RFC 6298, init 1 s, min 200 ms, max 60 s | a 1 s minimum would hide the estimator at a 48 ms RTT; 200 ms is Linux TCP's minimum |
| backoff | `--backoff-reset 1` | an ACK that moves the window cancels the timeout backoff. With pure RFC 6298 + Karn, Go-Back-N under loss can go many round trips without a valid RTT sample and the RTO climbs to 60 s (GBN, 10 % loss: about 5 minutes instead of about 9 s). RTT sampling still follows Karn's rule. Use `--backoff-reset 0` for the pure RFC behaviour. |
| receiver idle timeout | 150 s | must exceed the sender's maximum RTO (60 s), otherwise the receiver can give up on a sender that is still correctly backing off |
| emulator timing | `--spin-us` 200 µs (Linux) / 1 ms + 2 ms sleep slices (macOS) | macOS delays timer wake-ups by up to ~5 ms; the emulator compensates, and `late_us` in its log shows the remaining error |

The runs made with the pure RFC 6298 settings (`--backoff-reset 0`, idle timeout 60 s) are kept in
`runs/alt_pure_rfc6298/` for comparison. To regenerate them, run
`BACKOFF_RESET=0 IDLE_TIMEOUT_MS=60000 RUNS_DIR=runs/alt_pure_rfc6298 scripts/run_all.sh`.

> On a laptop, keep it plugged in and the lid open during long runs: a system sleep suspends all
> three processes. The experiment scripts call `caffeinate` on macOS for this reason.

---

## Running the programs by hand

Start the receiver and the emulator first, then the sender (three terminals):

```sh
bin/receiver --port 7000 --out received.bin --arq sr --window 16 --k 7 --log receiver.log
bin/emulator --scenario scenarios/baseline.txt --log emulator.log        # Ctrl-C to stop
bin/sender   --file data/testfile.bin --emu 127.0.0.1:6000 --arq sr --window 16 --k 7 --log sender.log
shasum -a 256 data/testfile.bin received.bin                             # sha256sum on Linux
```

Every program lists its options with `--help`. Exit codes are 0 (success), 1 (usage or configuration
error) and 2 (transfer failed).

---

## Repository layout

| Path | What |
|---|---|
| `src/sender.c`, `src/receiver.c`, `src/emulator.c` | the three programs (C11, POSIX, standard C library only) |
| `src/common/` | packet codec, CRC-32, sequence-number rules, RTO estimator, logging, PRNG |
| `scenarios/` | baseline, rule test and Experiment 5 scenario files |
| `scripts/run_one.sh`, `scripts/run_all.sh`, `experiments/` | one run / all runs / each experiment |
| `analysis/metrics.py`, `analysis/aggregate.py` | metrics per run, one CSV per experiment |
| `analysis/theory.py`, `analysis/plot_all.py`, `analysis/plot_fsm.py` | theoretical checks, experiment plots, and clean FSM diagram rendering (PNG/PDF/SVG) |
| `report/` | technical report (`report.pdf`, Overleaf-ready `report.tex`), protocol spec (`protocol_spec.pdf`, `protocol_spec.tex`), `figures/` |
| `helper/` | scenario playground (`try.sh`, `compare.sh`, `timeline.py`, presets) |
| `tests/` | unit tests and end-to-end tests |
| `docs/` | overview, explainer, protocol spec, log format, `DEMO_GUIDE.md`, state machines (`docs/fsm/`) |
| `runs/` | logs and results of every experiment run |
| `data/testfile.bin` | the 262 144-byte test file (`scripts/gen_testfile.py` regenerates it) |

---

## Reference

<details>
<summary><b>sender options</b></summary>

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
| `--backoff-reset 0\|1` | `1` | 1: an ACK advancing `base` cancels the timeout backoff; 0: pure RFC 6298 |
| `--run-id STR` | | written to the log header |
</details>

<details>
<summary><b>receiver options</b></summary>

| Option | Default | Meaning |
|---|---|---|
| `--out PATH` | (required) | where the received file is written |
| `--log PATH` | (required) | event log |
| `--port N` | `7000` | UDP port |
| `--arq`, `--window`, `--k`, `--payload` | `sr`, `16`, `7`, `1024` | must match the sender (checked at START) |
| `--linger-ms MS` | `3000` | after completion, exit after this long without traffic |
| `--idle-timeout-ms MS` | `150000` | before completion, give up after this long without traffic (keep above `--rto-max`) |
| `--run-id STR` | | written to the log header |
</details>

<details>
<summary><b>emulator options</b></summary>

| Option | Default | Meaning |
|---|---|---|
| `--scenario PATH` | (required) | scenario file |
| `--log PATH` | (required) | event log |
| `--seed N` | scenario `seed` | overrides the seed |
| `--set key=value` | | override any scenario key; repeatable, applied after the file |
| `--sender-port N` | `6000` | socket A: the sender sends here |
| `--receiver-port N` | `6001` | socket B: DATA leaves from here, ACKs arrive here |
| `--receiver HOST:PORT` | `127.0.0.1:7000` | receiver address |
| `--run-dir DIR` | | also write `DIR/effective_scenario.txt` |
| `--idle-exit-ms N` | `0` (never) | exit after N ms with no traffic and nothing pending |
| `--spin-us N` | `200` Linux / `1000` macOS | busy-wait the last N µs before a delivery |
| `--run-id STR` | | written to the log header |
</details>

<details>
<summary><b>run_one.sh options</b></summary>

`--dir DIR` (required), `--arq`, `--window`, `--k`, `--payload`, `--scenario FILE`, `--seed N`,
`--set key=value` (repeatable), `--file`, `--rto-init`, `--rto-min`, `--rto-max`, `--max-retries`,
`--backoff-reset 0|1`, `--linger-ms`, `--idle-timeout-ms`, `--timeout SEC` (watchdog, 900).
Environment: `PORT_BASE` (default 6000; uses PORT_BASE, +1 and +1000, so parallel runs need
different values), `BACKOFF_RESET`, `SPIN_US`.
</details>

<details>
<summary><b>scenario files and per-packet rules</b></summary>

Text, `key = value`, `#` starts a comment. Later lines (and `--set`) override earlier ones.

| Key | Default | Meaning |
|---|---|---|
| `rate_bps` | 1000000 | link rate, both directions (bit/s; 0 = infinite) |
| `rate_fwd_bps`, `rate_rev_bps` | | per direction |
| `delay_ms` | 20 | propagation delay, both directions |
| `delay_fwd_ms`, `delay_rev_ms` | | per direction |
| `jitter_ms` | 0 | uniform jitter ±j (never reorders) |
| `jitter_fwd_ms`, `jitter_rev_ms` | | per direction |
| `queue_cap` | 128 | FIFO capacity per direction, packets |
| `loss_data` / `loss_ack` | 0 | DATA / ACK loss probability |
| `corrupt` | 0 | probability of flipping one random bit (all types, both directions) |
| `duplicate` | 0 | probability of delivering a packet twice |
| `reorder` | 0 | probability of holding a packet until after the next one |
| `reorder_hold_max_ms` | 100 | a held packet is released after this long anyway |
| `seed` | 1 | PRNG seed (`--seed` overrides) |

```
rule <drop|delay|corrupt|duplicate> <data|ack|start|start_ack|any> <selector> [ms=<extra delay>]
  selector: idx=N | idx=A-B    N-th datagram of that type (0-based, retransmissions included)
            seq=S [occ=N]      wire number S, N-th occurrence (1-based)

rule drop  data idx=12              # drop the 12th DATA datagram
rule delay ack  seq=30 occ=1 ms=200 # first ACK numbered 30 arrives 200 ms late
rule drop  ack  idx=100-104         # lose a burst of 5 ACKs
```

A matching rule replaces the random stages (loss, corruption, duplication, reordering) for that packet.
</details>

<details>
<summary><b>metrics (analysis/metrics.py)</b></summary>

| Metric | Definition |
|---|---|
| completion time | t(first sender `ACK_RECV` with `base == total`) − t(first sender `SEND`) |
| goodput | file bytes × 8 / completion time |
| retransmission overhead | Σ bytes of `RETX` / Σ bytes of (`SEND` + `RETX`), DATA only |
| link utilization | Σ (tx_end − tx_start) of forward first-transmission DATA (`retx=0`, `copy=0`) / completion time |
| integrity | SHA-256(original) == SHA-256(received) |
| RTT / RTO | `rtt.csv`: every sample with SRTT, RTTVAR, RTO, plus every timeout |
| `retx_already_received` | retransmissions of a packet the receiver had already accepted |
| `retx_prev_copy_intact` | retransmissions whose previous copy the emulator neither dropped nor corrupted |

The log format is documented in [`docs/LOGFORMAT.md`](docs/LOGFORMAT.md).
</details>
