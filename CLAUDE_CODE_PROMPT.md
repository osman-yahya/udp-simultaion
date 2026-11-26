# BLG 337E Project 1: Reliable Data Transfer over UDP (build prompt for Claude Code)

You are building the full software system for a 2-person university networking project. I (the user) own the implementation; my teammate owns the experiments and the technical report. Your job is the implementation plus the tooling my teammate needs to run experiments and compute metrics.

**Language:** talk to me in Turkish. Write all code, comments, commit messages and documentation in English, because the course (BLG 337E) is taught in English.

**Deadline:** November 29, 23:59. Work in the phase order below, so that at any moment the most important parts already work.

The original assignment is in `docs/assignment.pdf`. Read it first. If anything in this prompt conflicts with the PDF, the PDF wins: stop and tell me about the conflict.

---

## 0. Hard constraints from the assignment

- Three separate programs in **C (C11) with the POSIX API on Linux, standard C library only**: `sender`, `receiver`, `emulator`. No zlib, no third-party libraries, no pthreads needed. Analysis scripts may use any language (use Python 3).
- All three run on `127.0.0.1` and talk **only via UDP datagrams**. Sender → emulator → receiver for DATA, and ACKs travel back the same path. **Sender and receiver never talk directly.** Data flows one way only. The receiver sends only ACKs and control packets, never data.
- **Every parameter** must be settable at run time without recompiling: ARQ protocol, W, k, max payload size, all impairment parameters and the random seed. All of them must be documented in the README. In the demo we will be asked to change them and rerun.
- **Binary packet header** with fixed-size fields. Mandatory fields: type (at least DATA and ACK), one number field (seq in DATA, ack number in ACK), payload length, and CRC-32.
- Sequence numbers are counted **modulo 2^k**. k is a run-time parameter given to both sender and receiver, with 3 ≤ k ≤ 8. The number field keeps a fixed size; k only limits how many of its bits are used.
- **CRC-32 (IEEE 802.3, reflected poly 0xEDB88320) implemented by us**, covering header and payload. Do not rely on UDP's checksum.
- Implement **Stop-and-Wait, Go-Back-N and Selective Repeat**, selectable at run time together with W and k. The receiver must handle duplicates, delayed old packets and (for SR) out-of-order packets.
- **No fixed timeout.** The RTO is estimated from RTT samples using RFC 6298. Karn's rule applies.
- Timestamps in logs must have **at least microsecond resolution**. All metrics are computed **from the logs** by analysis scripts.
- The emulator is **deterministic given (scenario, seed)**.

---

## 1. Design decisions (already agreed; do not change without asking me)

### 1.1 Packet format: 10-byte fixed header + payload, all multi-byte fields in network byte order

| Offset | Size | Field   | Meaning |
|-------:|-----:|---------|---------|
| 0 | 1 | `type`  | 1 = DATA, 2 = ACK, 3 = START, 4 = START_ACK |
| 1 | 1 | `flags` | bit0 = RETX (sender sets it on retransmitted DATA). Other bits are 0 |
| 2 | 2 | `num`   | DATA: seq number; ACK: ack number; START / START_ACK: 0. Only the low k bits are used; a value ≥ 2^k is malformed |
| 4 | 2 | `len`   | payload length in bytes |
| 6 | 4 | `crc32` | CRC-32 over header (with this field set to 0) plus payload |
| 10 | len | payload | |

- Serialize field by field into a byte buffer. **Never send a C struct directly**, because padding and endianness make that unreliable.
- Validation order on receipt:
  1. datagram size ≥ 10
  2. `len == size − 10`
  3. CRC matches
  4. type is known and `num < 2^k`

  Any failure → drop silently and log it (CORRUPT or MALFORMED). **Never ACK a corrupted packet.**
- **Justification for the `RETX` flag (goes in the spec):** it is used *only for measurement*. It lets the emulator log tell first transmissions apart from retransmissions, which the link-utilization metric needs. Protocol logic on both ends ignores it.
- **START payload** (14 bytes):
  - `file_size` uint64
  - `arq` uint8 (0 = sw, 1 = gbn, 2 = sr)
  - `k` uint8
  - `W` uint16
  - `max_payload` uint16

  The receiver checks arq, k, W and max_payload against its own CLI configuration. On a mismatch it logs CONFIG_MISMATCH and exits with code 1. The total number of packets is `ceil(file_size / max_payload)`; an empty file means 0 DATA packets.
- **Justification for START / START_ACK (goes in the spec):** the receiver must know when the transfer is complete. Sending min/max sequence numbers would be meaningless because sequence numbers wrap (256 packets but only 128 numbers at k=7). So we send the file size once, protected by its own timer and ACK.

### 1.2 Connection lifecycle

1. The sender sends START and arms a timer (RTO, with backoff). It retransmits START until START_ACK arrives, up to `--max-retries` times.
2. The receiver answers *every* START with START_ACK, including duplicates and START packets that arrive late during the data phase. The sender ignores START_ACK once the handshake is done.
3. **Do not take an RTT sample from the handshake.** Reason: with large W, the first window's RTT grows because of self-induced queueing, and an RTO seeded from the small handshake RTT causes spurious timeouts. The first window uses `rto_init`.
4. The data phase runs with the selected ARQ. **Completion time** is measured from the first DATA send to the ACK that completes the transfer; the handshake is not counted.
5. The sender exits when every DATA packet is acknowledged (log DONE, exit 0). If one packet times out `--max-retries` consecutive times, it logs FAIL and exits with code 2.
6. Once the receiver has delivered all `total` packets, it writes the file and then **lingers**. During this time it keeps answering retransmitted DATA (re-ACK) and START. It exits once `--linger-ms` passes with no packet received, similar to TCP's TIME_WAIT. The reason: the last ACK may be lost.
7. Before completion, if the receiver gets no packet for `--idle-timeout-ms`, it writes what it has, logs FAIL and exits with code 2.
8. **No run may hang.** Every program must terminate on its own (or on SIGTERM for the emulator).

### 1.3 Sequence numbers: absolute inside, mod 2^k on the wire

- Inside the programs, every counter is an **absolute** `uint32_t` (0, 1, 2, …). The wire value is `abs % M`, where `M = 1 << k`.
- Put the modular arithmetic in one helper:

  ```c
  fwd(a, b) = (a + M - (b % M)) % M   /* forward distance from b to a, both mod M */
  ```

- Use these mapping rules exactly. They are the textbook rules, and they make Experiment 5 fail in the textbook way.

| Where | Rule |
|---|---|
| SR sender, on ACK `a` | `off = fwd(a, base)`. If `off < nextseq − base`, then `n = base + off` and mark n as acked. Otherwise it is an old or duplicate ACK: ignore it and log it. |
| GBN sender, on ACK `a` (cumulative) | `off = fwd(a, base)`. If `off < nextseq − base`, every packet ≤ `base + off` is acked and `base = base + off + 1`. Otherwise ignore it. |
| SR receiver, on DATA `s` | `off = fwd(s, rcv_base)`. If `off < W` and `rcv_base + off < total`, the packet is **in the current window**: buffer it if new, then ACK `s`. Otherwise compute `back = fwd(rcv_base, s)`. If `1 ≤ back ≤ W` and `back ≤ rcv_base`, it is **old and already delivered**: re-ACK `s` and drop the data. Otherwise ignore it. **The current-window check must come first.** |
| GBN receiver, on DATA `s` | If `s == expected % M` and `expected < total`: accept it, deliver it, `expected++`, and send ACK `(expected − 1) % M`. Otherwise discard it and, if `expected > 0`, re-send ACK `(expected − 1) % M`. If nothing has been delivered yet, send no ACK. |
| Stop-and-Wait | Use the SR code path with W forced to 1, and log `arq=sw`. Document that SW is SR/GBN with W = 1. |

- After the in-order part is delivered, the SR receiver advances `rcv_base` over every contiguous buffered packet.
- **Do not add any hidden absolute sequence number, epoch or bitmap/SACK** to the packets. **Do not clamp W to the theoretical limits.** Allow `1 ≤ W ≤ 2^k` and only print a warning when W > 2^k − 1 (GBN) or W > 2^(k−1) (SR). Experiment 5 must be able to break the protocol.
- **Receiver file reconstruction:**
  - Allocate a buffer of `file_size` bytes.
  - When packet `abs` is delivered, copy its payload to offset `abs * max_payload`, with length `min(len, file_size − offset)`. Ignore any `abs ≥ total`.
  - Write the whole buffer to `--out` at completion, or at FAIL.

  As a result, a packet that was mis-sequenced during Experiment 5 corrupts the file. The transfer still finishes, and the SHA-256 hash then differs from the original.

### 1.4 Sender event loop: single thread, no per-packet threads

- One loop built on `poll()` (or `pselect()` for sub-millisecond timeouts). The poll timeout is the time until the earliest deadline (round up so the loop never busy-spins).
- On each iteration:
  1. Send new packets while `nextseq < base + W && nextseq < total`.
  2. Process every ACK that is ready.
  3. Retransmit every packet whose deadline has expired.
- **SR timers:** each outstanding packet has its own deadline (`send_time + current RTO`). When one expires, retransmit only that packet, set `retx = 1`, and set a new deadline.
- **GBN timer:** one timer for `base`. On timeout, retransmit everything in `[base, nextseq)` and restart the timer. When an ACK advances `base`, restart the timer if packets are still outstanding, otherwise stop it.
- **Backoff:**
  - On a timeout, `RTO = min(2·RTO, rto_max)`.
  - For SR, back off **only when the expiring packet is `base`** (the oldest unacked packet). Other packets expiring in the same burst are retransmitted with the current RTO; otherwise W simultaneous expiries would multiply the RTO by 2^W.
  - GBN backs off once per timeout event.
  - The next valid RTT sample recomputes the RTO from SRTT and RTTVAR. Document all of this.
- **Time source:** `clock_gettime(CLOCK_MONOTONIC)` in µs in all three programs. It is shared across processes on the same machine, so the timestamps in the three logs are directly comparable.
- Set `SO_RCVBUF` / `SO_SNDBUF` large (for example 4 MB) on every socket so the loopback never drops packets itself.

### 1.5 RTO estimator: RFC 6298

```
first sample R:  SRTT = R;  RTTVAR = R/2
later samples:   RTTVAR = (1-β)·RTTVAR + β·|SRTT - R|   (update RTTVAR first, using the old SRTT)
                 SRTT   = (1-α)·SRTT   + α·R
RTO = clamp(SRTT + max(G, 4·RTTVAR), rto_min, rto_max)
α = 1/8, β = 1/4, K = 4, G = 1 µs
```

- Defaults (all CLI parameters): `rto_init = 1000 ms`, `rto_min = 200 ms`, `rto_max = 60000 ms`. RFC 6298 recommends a 1 s minimum. We use 200 ms because the baseline RTT is about 48 ms and a 1 s floor would hide the estimator's behaviour in Experiment 3. Write this rationale in the spec.
- **Karn's rule:** never take an RTT sample from a packet that was retransmitted.
  - SR: the sample is `now − send_time[n]` for the acked packet n, if `retx[n] == 0`.
  - GBN: the sample is taken from packet `n = base + off` (the newest packet this cumulative ACK covers), if it was never retransmitted.
- Log every sample: `R`, SRTT, RTTVAR, the unclamped RTO and the clamped RTO.
- **Expected phenomenon. Do not hack around it, report it to me:** with large W (for example 32) in the ideal network, the first window's RTT ramps up because of queueing at the emulator. That can cause a few spurious retransmissions early in the transfer. Measure how many happen at W = 32 (Phase 3). If they happen, tell me. We will either explain them in the report or raise `rto_min` and justify that choice.

### 1.6 Emulator

- **Sockets:**
  - Socket A is bound to `--sender-port` (default 6000). The sender sends to it, and the emulator learns the sender's address from the first datagram (log it).
  - Socket B is bound to `--receiver-port` (default 6001). DATA is forwarded from B to `--receiver` (default 127.0.0.1:7000). The receiver replies to the source address of the DATA it received, which is socket B, so it never learns the sender's address.
  - Direction `fwd` = sender → receiver. Direction `rev` = receiver → sender.
- **Full duplex:** each direction has its own link rate, FIFO queue, propagation delay and delivery ordering.
- **Pipeline for every datagram arriving in a direction**, in this order:
  1. **Per-packet rules** from the scenario file (§1.7). If a rule matches, apply its action and skip the probabilistic stages for that packet.
  2. **Loss:** DATA is dropped with probability `loss_data`, ACK with probability `loss_ack`. START and START_ACK are not subject to the loss probabilities. They are subject to rules, corruption, duplication and reordering.
  3. **Corruption** (all types, both directions): with probability `corrupt`, flip one uniformly random bit anywhere in the datagram (header or payload). Read the packet type for logging and for the loss decision **before** corrupting it.
  4. **Duplication** (all types): with probability `duplicate`, enqueue a second identical copy immediately after the original.
  5. **Reordering** (all types): with probability `reorder`, hold the packet back. Release it right after the next packet that passes the earlier stages in the same direction, so the held packet is enqueued right after that packet. A packet that arrives while another is held is never itself held. If no packet follows within `reorder_hold_max_ms` (default 100), release the held packet anyway. Document this limitation.
  6. **Link queue:** FIFO, capacity `queue_cap` packets (default 128) per direction. A packet counts toward the queue from arrival until its transmission ends. When the queue is full, tail-drop and log QDROP.
     - `tx_start = max(arrival, last_tx_end_dir)`
     - `tx_end = tx_start + L·8/R`, where L is the full UDP payload size (header + payload, 1034 bytes for a full DATA packet). IP/UDP overhead is not counted; document that.
  7. **Propagation + jitter:**
     - `deliver_at = tx_end + delay_dir + U(−j, +j)`, then `deliver_at = max(deliver_at, last_deliver_dir)`, so jitter never changes the delivery order.
     - A per-packet `delay` rule adds its extra milliseconds **after** this step and is exempt from the order constraint. That is how we create "delayed old packets".
- **Schedule from computed times, not from when the loop actually woke up**, so timer lateness never accumulates. Keep pending deliveries in a min-heap ordered by `deliver_at`, plus the held reorder slot for each direction. Use a single thread with `poll()`/`pselect()` on both sockets; the timeout is the time until the next delivery or reorder-hold expiry.
- **Determinism:**
  - Implement your own PRNG; do not use `rand()`.
  - Use a counter-based scheme: for the i-th datagram arriving in direction d, seed a small generator from `splitmix64(seed ^ (d << 56) ^ i)` and draw that packet's decisions from it in a fixed order (loss, corrupt + bit index, duplicate, reorder, jitter).
  - This way the decisions for the n-th packet never depend on how many random numbers earlier packets consumed, so the same scenario and seed reproduce the same impairments even when retransmission timing shifts slightly.
- The emulator exits cleanly on SIGINT/SIGTERM, flushing its log. It has an optional `--idle-exit-ms`.

### 1.7 Scenario file format (text, `key = value`, `#` comments)

```
# link, per direction (fwd = sender->receiver, rev = receiver->sender)
rate_bps        = 1000000      # shortcut: sets rate_fwd_bps and rate_rev_bps
delay_ms        = 20           # shortcut: sets delay_fwd_ms and delay_rev_ms
jitter_ms       = 0            # applies to both directions (jitter_fwd_ms / jitter_rev_ms override)
queue_cap       = 128
loss_data       = 0.0
loss_ack        = 0.0
corrupt         = 0.0
duplicate       = 0.0
reorder         = 0.0
reorder_hold_max_ms = 100
seed            = 1

# per-packet rules: rule <action> <type> <selector> [ms=<extra delay>]
#   action:   drop | delay | corrupt | duplicate
#   type:     data | ack | start | start_ack | any
#   selector: idx=N or idx=A-B -> the N-th packet of that type the emulator receives
#                                 (0-based, retransmissions included)
#             seq=S [occ=N]    -> wire number S, N-th occurrence (default 1st)
rule drop  data idx=12
rule delay ack  seq=30 occ=1 ms=200
rule drop  ack  idx=100-104
```

- The CLI `--seed N` overrides `seed`.
- Repeatable `--set key=value` options override any key, so experiment scripts don't need a separate file for every loss value.
- At startup, the emulator writes the **effective** configuration (after overrides, including the rules) to its log header and to `effective_scenario.txt` in the run directory, if one is given.

### 1.8 Logging: one CSV-like format for all three programs (teammate depends on this; keep it stable)

- Each log starts with `#` comment lines holding the program name, the full effective config, the run id and the start time.
- After that, one line per event:

```
t_us,prog,event,dir,type,seq,abs,plen,bytes,info
```

| Column | Content |
|---|---|
| `t_us` | CLOCK_MONOTONIC in µs |
| `prog` | S, R or E |
| `dir` | fwd / rev (emulator only, empty otherwise) |
| `seq` | wire number |
| `abs` | absolute number (sender and receiver; empty in the emulator) |
| `plen` | payload bytes |
| `bytes` | datagram bytes |
| `info` | `key=value` pairs separated by `;` (never commas) |

- **Sender events:** `START_SEND, START_RETX, START_ACK_RECV, SEND` (first transmission of DATA), `RETX, TIMEOUT` (info: rto_old, rto_new), `ACK_RECV` (info: newly_acked, base), `ACK_IGNORED, ACK_CORRUPT, RTT` (info: r, srtt, rttvar, rto_raw, rto), `DONE` (info: total_pkts, file_bytes), `FAIL` (info: reason).
- **Receiver events:** `START_RECV, START_ACK_SEND, RECV_NEW` (info: buffered or in-order), `RECV_DUP` (old, re-ACKed), `DISCARD` (out of window / GBN out of order), `CORRUPT, MALFORMED, ACK_SEND, DELIVER` (abs written into the buffer), `DONE, LINGER_END, FAIL, CONFIG_MISMATCH`.
- **Emulator events:**
  - `IN, DROP` (info: reason = loss | rule | qfull)
  - `CORRUPT` (info: bit)
  - `DUP, HOLD, RELEASE, DELAY_RULE`
  - `SCHED` (info: tx_start, tx_end, deliver_at, retx = flags bit0, qlen)
  - `OUT` (actual send time; info: late_us)
- Use a buffered `FILE*` with a large buffer and flush it at exit and on signals. **Never print per-packet lines to stdout.**
- Write `docs/LOGFORMAT.md` documenting every event and field. **Write it in Phase 1**, so my teammate can start the analysis scripts in parallel.

### 1.9 Metric definitions (to be computed by `analysis/metrics.py`, exactly like this)

- **Completion time** = t(`ACK_RECV` that makes base == total) − t(first `SEND`), from the sender log.
- **Goodput** = file_bytes · 8 / completion time (bit/s).
- **Retransmission overhead** = Σ bytes of `RETX` / Σ bytes of (`SEND` + `RETX`). DATA only, datagram bytes.
- **Link utilization** = Σ (tx_end − tx_start) over emulator `SCHED` lines with dir = fwd, type = DATA and retx = 0, divided by completion time.
- **Integrity** = SHA-256(original) == SHA-256(received).
- **RTT / RTO:** time series from the sender's `RTT` lines (and RTO changes at `TIMEOUT`).
- **Extra counts:** timeouts; spurious retransmissions (a RETX of a packet whose earlier copy the emulator did not drop); emulator drops by reason; corruptions detected at R and at S; duplicates seen at R.

---

## 2. CLI (use `getopt_long`; `--help` lists every option with its default)

```
sender   --file PATH --emu 127.0.0.1:6000 [--bind-port 0] --arq sw|gbn|sr --window 16 --k 7
         --payload 1024 --rto-init 1000 --rto-min 200 --rto-max 60000 --max-retries 50
         --log PATH [--run-id STR]
receiver --port 7000 --out PATH --arq sw|gbn|sr --window 16 --k 7 --payload 1024
         --linger-ms 3000 --idle-timeout-ms 60000 --log PATH [--run-id STR]
emulator --scenario PATH [--seed N] [--set key=value]... --sender-port 6000 --receiver-port 6001
         --receiver 127.0.0.1:7000 --log PATH [--run-dir DIR] [--idle-exit-ms N] [--run-id STR]
```

- Validate the arguments: k must be in 3..8, W in 1..2^k, payload in 1..(65507 − 10), probabilities in [0, 1].
- Exit codes: 0 = success, 1 = usage or config error, 2 = transfer failed.

---

## 3. Repository layout

```
Makefile                      # gcc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -D_POSIX_C_SOURCE=200809L
README.md                     # build, run, every parameter, scenario format, how to reproduce every experiment
docs/assignment.pdf
docs/PROTOCOL.md              # protocol specification (see Phase 6)
docs/LOGFORMAT.md
docs/fsm/*.dot (+ rendered .svg/.png if graphviz `dot` is available)
AI_USAGE.md                   # short factual list of what was done with Claude Code (for the report's AI statement)
src/common/  crc32.[ch] packet.[ch] seqnum.[ch] rto.[ch] log.[ch] clock.[ch] rng.[ch] util.[ch]
src/sender.c  src/receiver.c  src/emulator.c   (split further if a file gets large)
tests/                        # unit tests + integration tests (make test)
data/testfile.bin             # exactly 262144 bytes (256 KiB = 256 full packets), generated deterministically, committed
scenarios/baseline.txt  scenarios/exp*/...
scripts/run_one.sh  scripts/run_all.sh  experiments/exp1.sh ... exp5.sh
analysis/metrics.py  analysis/aggregate.py
runs/<experiment>/<run_name>/ {sender.log, receiver.log, emulator.log, effective_scenario.txt, params.txt, received.bin, result.txt, summary.json}
```

- Generate `data/testfile.bin` with a fixed-seed generator, so it can be recreated byte for byte. Keep the generator script in the repo. The same file is used unchanged in every run; the assignment requires this.
- Initialize git and commit at the end of each phase with a clear message.

---

## 4. Work plan (in this order; after each phase, run its checks and give me a short Turkish status report)

### Phase 1: Common code + SR end-to-end without the emulator (most important)

- Write `crc32`, `packet` encode/decode, `seqnum` helpers, `rto`, `log`, `clock` and `rng`.
- Unit tests:
  - `crc32("123456789") == 0xCBF43926`
  - packet round trip, and a single flipped bit makes the CRC check fail
  - `fwd()` and every mapping rule in §1.3 across the wraparound for k = 3 and k = 7
  - RTO arithmetic checked by hand against RFC 6298
- Sender and receiver with the START handshake and SR. Test them by pointing the sender's `--emu` directly at the receiver (development only). The SHA-256 hashes must match.
- Write `docs/LOGFORMAT.md` now.

### Phase 2: Emulator, link model only (rate, queue, delay, jitter, ordering, logging, determinism)

- Baseline scenario, SR W = 16, through the emulator: the hashes match.
- Check the link model against theory (§5).
- Run the same scenario and seed twice; the emulator's decisions (drops, corruptions, jitter values) must be identical.

### Phase 3: GBN and Stop-and-Wait

- Baseline runs for SW, GBN W ∈ {1, 2, 4, 8, 16, 32} and SR with the same W values. All hashes match; the timings agree with §5.
- Report the spurious-retransmission count at W = 32 (§1.5).

### Phase 4: Impairments + per-packet rules

- Loss, ACK loss, corruption, duplication, reordering and rules.
- For each ARQ: loss_data 0.05 and 0.10, corrupt 0.05, reorder 0.05, duplicate 0.05, loss_ack 0.05. Every hash must match.
- Delay 200 ms with jitter 20 ms, SW and SR W = 64.
- Rule tests: drop a specific DATA, delay a specific ACK by 200 ms (this creates an old, delayed packet), corrupt a specific packet.

### Phase 5: Tooling for my teammate

- **`scripts/run_one.sh`:** takes the run parameters, creates the run directory, saves the params, starts the receiver and the emulator, runs the sender under `timeout`, waits for the receiver, SIGTERMs the emulator, computes both SHA-256 hashes, writes `result.txt`, runs `metrics.py` to produce `summary.json`, and makes sure no process is left running.
- **`experiments/exp1.sh` … `exp5.sh`:** exactly the runs listed in the assignment, with fixed, recorded seeds. Allow an optional number of repetitions with different seeds for the probabilistic experiments. **`scripts/run_all.sh`** runs everything.
- **`analysis/metrics.py`** (Python 3, standard library only): implements §1.9 and also writes `rtt.csv` per run.
- **`analysis/aggregate.py`:** combines the summaries into one CSV per experiment.
- **Plots and the theoretical comparison are my teammate's job.** Produce clean CSVs that he can use for them.

**Experiment 5 (sequence-number limits), required behaviour:**

- The failure must be **deterministic** and must show up as a **SHA-256 mismatch, not a hang**.
- Construction: after the estimator has converged, drop one block of consecutive ACKs covering a whole window, for example `rule drop ack idx=100-(100+W_fail-1)`. Every packet in that window times out and is retransmitted. The receiver's window has already moved past those packets, so it accepts the old copies as new packets.
- Expected results:
  - **SR, k=3:** W=5 fails, W ≤ 4 works.
  - **GBN, k=3:** W=8 fails, W ≤ 7 works.
  - **k=4:** SR W=9 fails, W ≤ 8 works; GBN W=16 fails, W ≤ 15 works.
- Under the **same** rule set, every window up to the limit must deliver the file intact.
- Verify each case. Also verify that two runs of each failure produce the same received-file hash.
- Measure the runtime of the small-W cases. Several backed-off timeouts can make them slow; if they are, tell me before changing any parameter.

### Phase 6: Documentation

- **README.md:**
  - build
  - quick start
  - every CLI option and every scenario key with its default
  - rule syntax
  - how to reproduce every experiment
  - output layout
  - exit codes
- **docs/PROTOCOL.md** (the "protocol specification" deliverable):
  - packet format table and field justifications (RETX flag, START/START_ACK)
  - handshake and termination (linger, max retries, idle timeout)
  - sequence-number mapping rules and the window-size limits with their derivation: GBN W ≤ 2^k − 1, SR W ≤ 2^(k−1); explain why the receiver's current-window check comes first
  - ACK semantics for each protocol
  - the RTO estimator: parameters, the rto_min rationale, Karn's rule and the backoff policy
  - the emulator model (stage order, reorder hold limit, how link occupancy is counted)
  - known limitations
  - **state-machine diagrams:** sender and receiver for SW, GBN and SR (Graphviz `.dot` sources in `docs/fsm/`, rendered if possible, and the same diagrams as Mermaid in the markdown)
- **AI_USAGE.md:** a short factual list of what Claude Code did.

---

## 5. Sanity numbers to check the implementation against (baseline: 1 Mbit/s, 20 ms each way, 1024 B payload, 256 packets)

- DATA datagram 1034 B, so L/R = 8.272 ms. ACK 10 B → 0.08 ms.
- RTT₀ = 8.272 + 20 + 0.08 + 20 ≈ **48.35 ms**.
- **Stop-and-Wait:** completion ≈ 256 × 48.35 ms ≈ **12.38 s**; utilization ≈ 8.272 / 48.35 ≈ **17.1 %**.
- **Window W, no loss:** U ≈ min(1, W·8.272/48.35). The link saturates at W ≥ 6.
  - W=1 ≈ 12.4 s, W=2 ≈ 6.2 s, W=4 ≈ 3.1 s
  - W ≥ 8: completion ≈ 255 × 8.272 + 48.35 ms ≈ **2.16 s**, goodput ≈ 0.97 Mbit/s
- **Steady-state RTT once saturated** ≈ W × 8.272 ms (queueing), for example ≈ 132 ms at W = 16.
- Measured values should be within about 5 % of these. If they are not, find out why before moving on: the cause may be an emulator timing bug, a bug in counting L, or timer slop.

---

## 6. Do NOT

- Use zlib or any CRC library, `rand()`, threads, or any non-standard library in the C programs.
- Add hidden absolute sequence numbers, SACK bitmaps or any other mechanism that would stop Experiment 5 from failing.
- Use a fixed timeout, or tune the RTO to make a test pass without telling me.
- Compute the metrics inside the C programs. They only log; the scripts compute. A DONE line with counts is fine.
- Leave background processes running after a run or a test.
- Change the packet format, the log format or the CLI after Phase 1 without telling me, because my teammate is building on them.

When everything is done, give me a Turkish summary with:
- what works, and the results of `make test`
- a table of the sanity values (§5) against the measured values
- the Experiment 5 results
- known limitations
- the exact files and commands my teammate needs
