# Protocol specification

Reliable, unidirectional file transfer over UDP with Stop-and-Wait (SW), Go-Back-N (GBN) and
Selective Repeat (SR). Three processes (`sender`, `emulator`, `receiver`) exchange UDP datagrams on
127.0.0.1. The sender and receiver never talk directly: every datagram crosses the emulator.

```
 sender ──DATA/START──▶ [A:6000] emulator [B:6001] ──DATA/START──▶ receiver:7000
        ◀──ACK/START_ACK──                          ◀──ACK/START_ACK──
```

## 1. Packet format

Fixed 10-byte binary header, all multi-byte fields in network byte order. Packets are serialized
field by field into a byte buffer (C structs are never sent directly: padding and endianness
would make that unreliable).

| Offset | Size | Field   | Meaning |
|-------:|-----:|---------|---------|
| 0 | 1 | `type`  | 1 = DATA, 2 = ACK, 3 = START, 4 = START_ACK |
| 1 | 1 | `flags` | bit 0 = RETX (set by the sender on retransmitted DATA); other bits 0 |
| 2 | 2 | `num`   | DATA: sequence number; ACK: acknowledgment number; START/START_ACK: 0. Only the low *k* bits are used; a value ≥ 2^k is malformed |
| 4 | 2 | `len`   | payload length in bytes |
| 6 | 4 | `crc32` | CRC-32 over the header (with this field set to 0) followed by the payload |
| 10 | len | payload | |

A full DATA datagram at the baseline is 10 + 1024 = **1034 bytes**; an ACK is **10 bytes**.

**CRC-32.** IEEE 802.3, reflected polynomial `0xEDB88320`, initial value and final XOR
`0xFFFFFFFF`, table driven, implemented in `src/common/proto.c` (no library). The check value
`CRC("123456789") = 0xCBF43926` is a unit test. Because the CRC covers the whole datagram, every
single-bit error is detected (also unit-tested exhaustively for a 1034-byte packet). UDP's own
checksum is not relied on: the emulator corrupts the bytes *above* UDP.

**Validation order on receipt** (both ends): (1) datagram ≥ 10 bytes, (2) `len == size − 10`,
(3) CRC matches, (4) known type and `num < 2^k`. On any failure the datagram is dropped silently
and logged (`CORRUPT` for a CRC mismatch, `MALFORMED` otherwise). A corrupted packet is **never
acknowledged**; the sender's timer recovers it.

### Additional fields and packet types (justification)

* **`RETX` flag — measurement only.** The emulator cannot otherwise tell a first transmission from a
  retransmission, and the link-utilization metric counts only time spent on *new* data. Protocol
  logic on both ends ignores the flag.
* **`START` / `START_ACK`.** The receiver must know when the transfer is complete. The last
  sequence number cannot tell it, because sequence numbers wrap (256 packets but only 128 numbers
  at k = 7). So the sender transmits the file size once, protected by its own timer and ACK.
  START also carries the sender's configuration so a mismatch is detected instead of silently
  corrupting the file. START payload (14 bytes):

  | Offset | Size | Field |
  |---:|---:|---|
  | 0 | 8 | `file_size` (uint64) |
  | 8 | 1 | `arq` (0 = sw, 1 = gbn, 2 = sr) |
  | 9 | 1 | `k` |
  | 10 | 2 | `W` |
  | 12 | 2 | `max_payload` |

  Total packets = ⌈file_size / max_payload⌉ (an empty file has 0 DATA packets).

## 2. Connection lifecycle

1. **Handshake.** The sender sends START and arms a timer (RTO with exponential backoff); it
   retransmits START until START_ACK arrives, at most `--max-retries` times (then `FAIL`, exit 2).
2. The receiver answers **every** START with START_ACK, including duplicates and STARTs that arrive
   late during the data phase; the sender ignores START_ACK after the handshake. On a parameter
   mismatch the receiver logs `CONFIG_MISMATCH` and exits with code 1.
3. **No RTT sample is taken from the handshake** and the RTO is reset to `rto_init` for the data
   phase. With a large W the first window's RTT grows through self-induced queueing; an RTO seeded
   from the tiny handshake RTT would cause spurious timeouts.
4. **Data phase** with the selected ARQ (sections 3–4). Completion time is measured from the first
   DATA send to the ACK that completes the transfer; the handshake is not counted.
5. **Sender termination.** When every DATA packet is acknowledged the sender logs `DONE` and exits 0.
   If one packet (GBN: the window base) times out `--max-retries` consecutive times it logs `FAIL`
   and exits 2.
6. **Receiver termination.** Once all packets are delivered the receiver writes the file and
   **lingers** (like TCP TIME_WAIT): it keeps re-ACKing retransmitted DATA and answering START,
   and exits 0 once `--linger-ms` passes without any datagram. Reason: the last ACK may be lost.
7. Before completion, if no datagram arrives for `--idle-timeout-ms` (default 150 s), the receiver
   writes what it has, logs `FAIL` and exits 2. The default is deliberately larger than the sender's
   maximum RTO (60 s): a sender that has backed off to `rto_max` retransmits only every 60 s, and the
   receiver must not give up on it. No run can hang.

## 3. Sequence numbers

Inside both programs every counter is an **absolute** `uint32_t` (0, 1, 2, …). The wire value is
`abs mod M`, with `M = 2^k`, 3 ≤ k ≤ 8. All modular arithmetic uses one helper:

```
fwd(a, b) = (a + M − (b mod M)) mod M      // forward distance from b to a
```

| Where | Rule |
|---|---|
| SR sender, ACK `a` | `off = fwd(a, base)`. If `off < nextseq − base`: packet `n = base + off` is acked. Otherwise old/duplicate ACK: ignore and log. |
| GBN sender, ACK `a` (cumulative) | `off = fwd(a, base)`. If `off < nextseq − base`: every packet ≤ `base + off` is acked, `base = base + off + 1`. Otherwise ignore. |
| SR receiver, DATA `s` | `off = fwd(s, rcv_base)`. If `off < W` and `rcv_base + off < total`: **in the current window** → buffer if new, ACK `s`. Else `back = fwd(rcv_base, s)`; if `1 ≤ back ≤ W` and `back ≤ rcv_base`: **old, already delivered** → re-ACK `s`, drop the data. Otherwise ignore. |
| GBN receiver, DATA `s` | If `s == expected mod M` and `expected < total`: deliver, `expected++`, ACK `(expected − 1) mod M`. Otherwise discard and, if `expected > 0`, re-send ACK `(expected − 1) mod M`. |
| Stop-and-Wait | The SR code path with W forced to 1 (`arq=sw` in the logs). SW *is* SR (and GBN) with W = 1. |

After an in-order arrival the SR receiver advances `rcv_base` over every contiguous buffered packet.

No hidden absolute sequence number, epoch or SACK bitmap is carried, and **W is not clamped**:
`1 ≤ W ≤ 2^k` is accepted, with only a warning above the limits derived below. This is
deliberate, so Experiment 5 can break the protocol.

**Receiver file reconstruction.** A `file_size` buffer is allocated at START. Packet `abs` is
copied to offset `abs · max_payload` (length `min(len, file_size − offset)`); `abs ≥ total` is
ignored. The buffer is written to `--out` at completion (or at `FAIL`). A packet mis-sequenced by
aliasing therefore lands at the wrong offset: the transfer still completes, but the SHA-256 of
the received file differs.

### 3.1 Window-size limits (derivation)

Let the sender's window be `[b, b + W)`. In the worst case the receiver has received all W
packets and its own window has moved to `[b + W, b + 2W)` (SR) or its expected number is `b + W`
(GBN), while **every ACK was lost**. The sender then retransmits packets from `[b, b + W)`. The
receiver must not mistake any of them for a new packet.

* **GBN.** The receiver accepts only `expected mod M = (b + W) mod M`. The retransmitted wire
  numbers are `b mod M … (b + W − 1) mod M`. They differ from `(b + W) mod M` iff
  `W mod M ≠ 0` for all offsets 1..W, i.e. iff **W ≤ M − 1 = 2^k − 1**. At W = 2^k the
  retransmission of `b` carries exactly the number the receiver expects (`b + 2^k ≡ b`), and is
  accepted as packet `b + 2^k`.
* **SR.** The receiver accepts any number in `[(b + W) mod M, (b + 2W) mod M)`. The old numbers
  `[b, b + W)` and the new window `[b + W, b + 2W)` are 2W consecutive integers; they map to
  distinct residues iff **2W ≤ M, i.e. W ≤ 2^(k−1)**. At W = 2^(k−1) + 1, packet `b` aliases to
  `b + M`, which lies inside the new window.

**Why the current-window check comes first (SR receiver).** For W ≤ 2^(k−1) the two ranges are
disjoint, so the order does not matter. When the ranges overlap (W too large) the textbook
receiver cannot tell them apart; checking the current window first reproduces the textbook
failure (an old retransmission accepted as new data), which Experiment 5 demonstrates. Checking
"old" first would instead silently drop genuinely new packets and stall the transfer.

| k | M = 2^k | GBN max W | SR max W |
|--:|--:|--:|--:|
| 3 | 8 | 7 | 4 |
| 4 | 16 | 15 | 8 |
| 7 | 128 | 127 | 64 |
| 8 | 256 | 255 | 128 |

## 4. ACK semantics and timers

| | ACK meaning | Timers | On timeout |
|---|---|---|---|
| SW | ACK `s` = "packet `s` received" (individual) | one (the single outstanding packet) | retransmit it; RTO ×2 |
| GBN | ACK `a` = "everything up to `a` received" (cumulative) | one timer for `base`; restarted whenever `base` advances, stopped when nothing is outstanding | retransmit **all** of `[base, nextseq)`; RTO ×2 once per timeout event |
| SR | ACK `s` = "packet `s` received" (individual, buffered out of order) | one deadline per outstanding packet (`send_time + RTO`) | retransmit **only** that packet; RTO ×2 **only if it is `base`** |

SR backs off only for the oldest packet: when a burst of W packets expires together, doubling
once per expiry would multiply the RTO by 2^W. Other packets in the burst are retransmitted with
the current RTO.

The sender is single-threaded: one `pselect()` loop whose timeout is the earliest deadline; each
iteration (1) sends new packets while `nextseq < base + W` and `nextseq < total`, (2) processes
every ready ACK, (3) retransmits expired packets.

## 5. RTO estimator (RFC 6298)

```
first sample R:  SRTT = R;  RTTVAR = R/2
later samples:   RTTVAR = (1−β)·RTTVAR + β·|SRTT − R|     (uses the old SRTT)
                 SRTT   = (1−α)·SRTT   + α·R
RTO = clamp(SRTT + max(G, K·RTTVAR), rto_min, rto_max)
α = 1/8, β = 1/4, K = 4, G = 1 µs (clock granularity: CLOCK_MONOTONIC in µs)
```

| Parameter | Default | CLI |
|---|---|---|
| initial RTO | 1000 ms (RFC 6298 §2.1) | `--rto-init` |
| lower bound | **200 ms** | `--rto-min` |
| upper bound | 60 000 ms (RFC 6298 §2.5 allows ≥ 60 s) | `--rto-max` |

* **Why `rto_min = 200 ms` and not RFC 6298's 1 s.** The baseline RTT is ≈ 48 ms. A 1 s floor
  would dominate every timeout and hide the estimator's behaviour in Experiment 3 (which asks to
  show how the RTO tracks the RTT). 200 ms is the value Linux TCP uses (`TCP_RTO_MIN`).
* **Karn's rule.** No RTT sample is ever taken from a retransmitted packet (the ACK is
  ambiguous). SR: sample `now − send_time[n]` for the acked packet n if it was never
  retransmitted. GBN: sample the newest packet the cumulative ACK covers (`n = base + off`) if it
  was never retransmitted. The handshake is never sampled (section 2).
* **Backoff.** On a timeout `RTO = min(2·RTO, rto_max)`; the next valid sample recomputes the RTO
  from SRTT and RTTVAR, removing the backoff.
* **Backoff reset on progress (`--backoff-reset 1`, the default).** With Karn's rule a GBN
  sender under heavy loss can go a long time without a valid sample (after a timeout every
  outstanding packet is a retransmission), so a pure RFC 6298 backoff keeps doubling up to
  `rto_max` (GBN at 10 % loss: about 5 minutes instead of about 9 s). An ACK that advances `base`
  proves that the path delivers again, so it also cancels the backoff: the RTO is recomputed from
  the current SRTT and RTTVAR. RTT *sampling* is unchanged (still Karn). Consecutive timeouts of the
  same packet still double the RTO. `--backoff-reset 0` gives the pure RFC 6298 behaviour; those
  runs are kept in `runs/alt_pure_rfc6298/`. Every RTT sample is logged with SRTT, RTTVAR,
  the unclamped and the clamped RTO.

## 6. Impairment emulator model

Two sockets: A (`--sender-port`, the sender's destination; the sender's address is learned from
the first datagram) and B (`--receiver-port`, from which DATA is forwarded to `--receiver`; the
receiver replies to B and never learns the sender's address). Direction `fwd` = sender → receiver,
`rev` = receiver → sender. The link is **full duplex**: each direction has its own rate, FIFO
queue, propagation delay, jitter and delivery order.

Every datagram arriving in a direction goes through these stages in this order:

1. **Per-packet rules** (`rule <action> <type> <selector>`). If a rule matches, its action is
   applied and stages 2–5 are skipped for that datagram.
2. **Loss.** DATA is dropped with probability `loss_data`, ACK with `loss_ack`. START/START_ACK
   are not subject to the loss probabilities (only to rules, corruption, duplication, reordering).
3. **Corruption** (all types, both directions): with probability `corrupt` one uniformly random bit
   anywhere in the datagram is flipped. Type and number are read for logging and for the loss
   decision *before* corrupting.
4. **Duplication**: with probability `duplicate` a second identical copy is enqueued immediately
   after the original (it also occupies the link).
5. **Reordering**: with probability `reorder` the datagram is held back and enqueued right after
   the next datagram of the same direction that passes stages 1–4. A datagram arriving while
   another is held is never itself held. *Limitation:* if nothing follows within
   `reorder_hold_max_ms` (default 100 ms) the held datagram is released anyway (otherwise the
   last packet of a window could be held forever).
6. **Link queue.** FIFO with capacity `queue_cap` packets per direction; a packet counts toward the
   queue from arrival until its transmission ends; when full the packet is tail-dropped (`qfull`).
   `tx_start = max(arrival, last_tx_end)`, `tx_end = tx_start + L·8/R`, where **L is the UDP
   payload size** (header + payload: 1034 B for a full DATA packet). IP/UDP headers are not
   counted.
7. **Propagation + jitter.** `deliver_at = tx_end + delay + U(−j, +j)`, then
   `deliver_at = max(deliver_at, last_deliver_at)` so jitter never changes the delivery order.
   A `delay` rule adds its extra milliseconds *after* this step and is exempt from the ordering
   constraint; this is how a "delayed old packet" is created.

Delivery is **scheduled from computed times**, not from when the loop wakes up, so timer lateness
never accumulates. Pending deliveries live in a min-heap ordered by `deliver_at` (insertion order
breaks ties). To deliver on time despite OS timer slack, the loop sleeps until `--spin-us` before
the next deadline and then polls with a zero timeout (default 200 µs on Linux, 1 ms on macOS). On
macOS, where timers are coalesced by up to ~5 ms for longer sleeps, each sleep is additionally sliced
into pieces of at most 2 ms. The `OUT` event logs the actual lateness (`late_us`).

**Determinism.** The PRNG is our own splitmix64. For the i-th datagram arriving in direction d a
fresh generator is seeded with `splitmix64(seed ⊕ (d ≪ 56) ⊕ i)` and the decisions are drawn
in a fixed order: loss, corruption, corrupted bit, duplication, reordering, jitter. All six are
drawn for every datagram, whether used or not. Hence the decisions for the n-th datagram never
depend on how many random numbers earlier datagrams consumed: the same scenario and seed
reproduce the same impairments even when retransmission timing shifts slightly.

## 7. Known limitations

* Only one transfer per receiver process; the receiver trusts the first valid START.
* The emulator learns the sender address from the latest datagram on socket A (one sender at a time).
* The reorder hold is bounded by `reorder_hold_max_ms`, so a held packet at the very end of a
  burst is released after that time instead of "after the next packet".
* Link time counts UDP payload bytes only (no IP/UDP/Ethernet overhead).
* With `--backoff-reset 0` (pure RFC 6298 + Karn), GBN is very slow under high loss: the RTO climbs to
  `rto_max` when no valid samples arrive.
* With a large SR window (e.g. W = 32 at the baseline) the first window's RTT ramps up through
  queueing faster than SRTT follows it, so a few spurious timeouts happen early in the transfer.
* The receiver's idle timeout must stay above the sender's `--rto-max`. With both at 60 s (our first
  defaults) the receiver gave up on a correctly backed-off sender in Experiment 5 (GBN k = 4, W = 1,
  16 consecutive lost ACKs); hence the 150 s default.
* Exceeding the window limits of section 3.1 is allowed on purpose and can corrupt the file.
* The C code is written against POSIX (`pselect`, `clock_gettime`, `getopt_long`) and targets
  Linux; it also builds on macOS for development.

## 8. State machines

Graphviz sources are in `docs/fsm/*.dot` (`dot -Tsvg docs/fsm/sender_sr.dot -o sender_sr.svg`).
The same machines in Mermaid:

### Sender, Stop-and-Wait

```mermaid
stateDiagram-v2
    [*] --> Handshake: send START
    Handshake --> Handshake: timeout / RTO×2, resend START
    Handshake --> Ready: START_ACK / RTO = rto_init
    Handshake --> Fail: > max_retries
    Ready --> WaitAck: send DATA(base)
    WaitAck --> WaitAck: corrupt or old ACK / ignore
    WaitAck --> WaitAck: timeout / RTO×2, retransmit
    WaitAck --> Ready: ACK(base mod 2^k) / sample (Karn), base++
    WaitAck --> Done: ACK of last packet
    WaitAck --> Fail: > max_retries
    Done --> [*]
    Fail --> [*]
```

### Sender, Go-Back-N

```mermaid
stateDiagram-v2
    [*] --> Handshake
    Handshake --> Running: START_ACK
    Running --> Running: nextseq < base+W / send DATA(nextseq), start timer if stopped
    Running --> Running: ACK a in window / base = base+off+1, sample if never retx, restart/stop timer
    Running --> Running: ACK outside window / ignore
    Running --> Running: timeout / RTO×2, resend all of [base, nextseq)
    Running --> Done: base == total
    Running --> Fail: > max_retries consecutive timeouts
```

### Sender, Selective Repeat

```mermaid
stateDiagram-v2
    [*] --> Handshake
    Handshake --> Running: START_ACK
    Running --> Running: nextseq < base+W / send DATA(nextseq), arm its timer
    Running --> Running: ACK maps to n in window / mark acked, sample if never retx, slide base
    Running --> Running: ACK outside window / ignore
    Running --> Running: timer(n) expires / retransmit n; RTO×2 only if n == base
    Running --> Done: base == total
    Running --> Fail: n timed out > max_retries
```

### Receiver, Stop-and-Wait

```mermaid
stateDiagram-v2
    [*] --> WaitStart
    WaitStart --> WaitData: START ok / START_ACK
    WaitStart --> Mismatch: START with other params / exit 1
    WaitData --> WaitData: DATA(rcv_base mod 2^k) / store, deliver, ACK, rcv_base++
    WaitData --> WaitData: DATA(rcv_base-1) / re-ACK
    WaitData --> WaitData: corrupt / drop silently
    WaitData --> Linger: rcv_base == total / write file
    WaitData --> Fail: idle timeout / write partial file, exit 2
    Linger --> Linger: any DATA / re-ACK; START / START_ACK
    Linger --> [*]: linger_ms without traffic / exit 0
```

### Receiver, Go-Back-N

```mermaid
stateDiagram-v2
    [*] --> WaitStart
    WaitStart --> Receiving: START ok / START_ACK
    Receiving --> Receiving: s == expected mod 2^k / deliver, expected++, ACK(expected-1)
    Receiving --> Receiving: other DATA / discard, ACK(expected-1) if expected > 0
    Receiving --> Receiving: corrupt / drop silently
    Receiving --> Linger: expected == total / write file
    Receiving --> Fail: idle timeout
    Linger --> Linger: DATA / ACK(total-1)
    Linger --> [*]: linger_ms without traffic
```

### Receiver, Selective Repeat

```mermaid
stateDiagram-v2
    [*] --> WaitStart
    WaitStart --> Receiving: START ok / START_ACK
    Receiving --> Receiving: fwd(s, rcv_base) < W (checked first) / buffer if new, ACK s, deliver contiguous
    Receiving --> Receiving: 1 ≤ fwd(rcv_base, s) ≤ W / old: re-ACK s
    Receiving --> Receiving: otherwise / ignore
    Receiving --> Receiving: corrupt / drop silently
    Receiving --> Linger: rcv_base == total / write file
    Receiving --> Fail: idle timeout
    Linger --> Linger: old DATA / re-ACK
    Linger --> [*]: linger_ms without traffic
```
