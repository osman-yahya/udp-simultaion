# Log format

All three programs write the same line-oriented, CSV-like format. The analysis scripts
(`analysis/metrics.py`) depend on it, so the format is stable.

## Header

Each log starts with `#` comment lines:

```
# prog=sender run_id=exp1/sr_w16 start_us=408622140245
# config file=... file_bytes=262144 total_pkts=256 emu=127.0.0.1:6000 arq=sr window=16 k=7 payload=1024 ...
# t_us,prog,event,dir,type,seq,abs,plen,bytes,info
```

The emulator also writes the **effective scenario** (after `--set` / `--seed` overrides, including
rules), one key per line, prefixed by `# scenario `. The same content goes to
`effective_scenario.txt` in the run directory when `--run-dir` is given.

## Event lines

```
t_us,prog,event,dir,type,seq,abs,plen,bytes,info
```

| Column  | Content |
|---------|---------|
| `t_us`  | `CLOCK_MONOTONIC` in microseconds. The clock is shared by all processes on the machine, so the three logs can be compared directly. |
| `prog`  | `S` (sender), `R` (receiver), `E` (emulator) |
| `event` | event name (tables below) |
| `dir`   | `fwd` (sender→receiver) / `rev` (receiver→sender). Emulator only; empty otherwise |
| `type`  | `DATA`, `ACK`, `START`, `START_ACK` (`UNK` if unknown); empty when not applicable |
| `seq`   | wire number (`num` field: 0 … 2^k−1) |
| `abs`   | absolute packet number (0, 1, 2, …) as the sender / receiver interprets it; always empty in the emulator |
| `plen`  | payload bytes |
| `bytes` | full datagram bytes (header + payload) |
| `info`  | `key=value` pairs separated by `;` (never commas) |

Empty numeric columns are left empty.

## Sender events (`prog = S`)

| Event | Meaning | info |
|-------|---------|------|
| `START_SEND` | first START sent | `rto` (µs) |
| `START_RETX` | START retransmitted after a timeout | `rto` |
| `START_ACK_RECV` | handshake finished | |
| `SEND` | first transmission of DATA `abs` | `tx` = index of this DATA datagram among all DATA datagrams sent (0-based; equals the emulator's DATA `tidx`), `rto` |
| `RETX` | retransmission of DATA `abs` (RETX flag set on the wire) | `tx`, `rto` |
| `TIMEOUT` | a timer expired (`type` = DATA or START) | `rto_old`, `rto_new` (µs); GBN also `outstanding` |
| `ACK_RECV` | a valid ACK mapped to packet `abs` | `newly_acked` (packets newly acknowledged by this ACK), `base` (after processing) |
| `ACK_IGNORED` | valid packet that was not used | `reason` = `old` (outside `[base, nextseq)`), `late_start_ack`, `type`, `before_start`; `base` |
| `ACK_CORRUPT` | datagram failed validation | `reason` = `short`, `len`, `crc`, `type`, `num` |
| `RTT` | an RTT sample (Karn: only never-retransmitted packets) | `r`, `srtt`, `rttvar`, `rto_raw` (unclamped), `rto` (clamped), all µs |
| `DONE` | every DATA packet acknowledged, exit 0 | `total_pkts`, `file_bytes`, `tx`, `sends`, `retx`, `timeouts`, `ack_corrupt`, `ack_ignored` |
| `FAIL` | gave up, exit 2 | `reason` (`max_retries`, `start_max_retries`, `signal`), `base`, `total` |

## Receiver events (`prog = R`)

| Event | Meaning | info |
|-------|---------|------|
| `START_RECV` | START received | `dup` (1 if already started), `file_bytes`, `arq`, `k`, `window`, `payload` |
| `START_ACK_SEND` | START_ACK sent (for every START) | |
| `CONFIG_MISMATCH` | sender parameters differ, exit 1 | `sender_arq`, `sender_k`, `sender_window`, `sender_payload` |
| `RECV_NEW` | new DATA accepted (`abs` = where it goes) | `mode` = `in-order` / `buffered`; `rcv_base` (SR) or `expected` (GBN) |
| `RECV_DUP` | duplicate DATA, re-ACKed | `where` = `buffered` (SR, already in window buffer) / `old` (already delivered) |
| `DISCARD` | DATA dropped without being stored | `reason` = `out_of_window` (SR), `out_of_order` (GBN), `no_start`, `type` |
| `CORRUPT` | CRC mismatch | `reason=crc` |
| `MALFORMED` | other validation failure | `reason` = `short`, `len`, `type`, `num`, `plen`, `start_len` |
| `ACK_SEND` | ACK sent; `seq` = ack number, `abs` = packet it refers to | |
| `DELIVER` | packet `abs` became in-order (its payload is in the file buffer) | |
| `DONE` | all packets delivered, file written | `total_pkts`, `file_bytes` |
| `LINGER_END` | exit 0 after lingering | `reason` (`idle`/`signal`) and counters |
| `FAIL` | idle timeout before completion (partial file written), exit 2 | `reason` and counters |

## Emulator events (`prog = E`)

Every emulator line has `pid` in `info`: the index of the datagram among all datagrams that
arrived in that direction (0-based). `type`/`seq` are read **before** any corruption.

| Event | Meaning | info |
|-------|---------|------|
| `PEER` | sender address learned / changed | `sender` |
| `IN` | datagram arrived | `tidx` (index among datagrams of the same type; this is what `rule ... idx=` matches), `retx` (RETX flag) |
| `DROP` | discarded | `reason` = `loss`, `rule`, `qfull` (tail drop, also `qlen`, `copy`), `no_sender_addr` |
| `CORRUPT` | one bit flipped | `bit` (bit index within the datagram) |
| `DUP` | will be sent twice | `reason` = `prob` / `rule` |
| `HOLD` | held back for reordering | `until` (latest release time) |
| `RELEASE` | held datagram enqueued | `reason` = `next` (+ `after_pid`) / `timeout` |
| `DELAY_RULE` | extra delay from a rule | `extra_us` |
| `SCHED` | placed on the link | `tx_start`, `tx_end`, `deliver_at`, `retx`, `qlen` (incl. this packet), `copy` (0 original, 1 duplicate), `jitter_us` |
| `OUT` | actually sent to the endpoint | `copy`, `deliver_at`, `late_us` = actual − scheduled |
| `EXIT` | emulator stopped | `pending`, `reason` |

## Useful joins

* Sender `SEND`/`RETX` with `tx = N` ↔ emulator `IN` with `type = DATA` and `tidx = N`
  (loopback preserves order) ↔ all other emulator lines with the same `dir` and `pid`.
* Link utilization uses `SCHED` lines with `dir=fwd`, `type=DATA`, `retx=0`, `copy=0`.
