#!/usr/bin/env python3
"""
Generate standalone Protocol Specification deliverable (HTML + Overleaf-ready LaTeX)
from docs/PROTOCOL.md, docs/LOGFORMAT.md, and clean FSM figures.

Outputs:
  - report/protocol_spec.html
  - report/protocol_spec.tex
"""

import argparse
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_html():
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>BLG 337E Project 1 — Protocol Specification</title>
<style>
@page {
  size: A4;
  margin: 22mm 20mm 22mm 20mm;
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 9pt sans-serif; color: #666; }
}
* { box-sizing: border-box; }
body {
  font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
  font-size: 10.6pt;
  line-height: 1.78;
  color: #1c242b;
  margin: 0;
  padding: 0;
  background: #fff;
}
.cover {
  border-bottom: 2px solid #0072B2;
  padding-bottom: 20px;
  margin-bottom: 28px;
}
.kicker {
  font-size: 9pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #0072B2;
}
h1 {
  font-size: 20.5pt;
  margin: 8px 0 10px 0;
  color: #111820;
  line-height: 1.26;
}
.subtitle { font-size: 11pt; color: #4a5568; margin: 0 0 14px 0; line-height: 1.5; }
.meta-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px 24px;
  font-size: 9.5pt;
  line-height: 1.56;
  background: #f7f9fb;
  border: 1px solid #dfe6ed;
  border-radius: 6px;
  padding: 14px 18px;
}
h2 {
  font-size: 14.2pt;
  color: #0b3c5d;
  border-bottom: 1px solid #d5dde5;
  padding-bottom: 6px;
  margin: 36px 0 16px 0;
  break-after: avoid;
}
h3 {
  font-size: 11.6pt;
  color: #1d3557;
  margin: 26px 0 11px 0;
  break-after: avoid;
}
p { margin: 12px 0 16px 0; text-align: justify; }
ul, ol { margin: 12px 0 18px 0; padding-left: 24px; }
li { margin: 8px 0; line-height: 1.74; }
code {
  font-family: Consolas, "Courier New", monospace;
  font-size: 8.8pt;
  background: #f2f4f7;
  padding: 1px 5px;
  border-radius: 3px;
  overflow-wrap: anywhere;
}
td code { overflow-wrap: normal; }
pre.arch {
  font-family: Consolas, "Courier New", monospace;
  font-size: 8.4pt;
  line-height: 1.55;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  padding: 13px 14px;
  margin: 18px 0;
  white-space: pre;
  break-inside: avoid;
}
.eq {
  font-family: "Cambria Math", "Times New Roman", Georgia, serif;
  background: #f8fafc;
  border-left: 3px solid #0072B2;
  padding: 15px 18px;
  margin: 20px 0;
  font-size: 10.2pt;
  line-height: 2.05;
  break-inside: avoid;
}
.callout {
  background: #f8fafc;
  border: 1px solid #d9e2ec;
  border-left: 4px solid #009E73;
  border-radius: 4px;
  padding: 15px 18px;
  margin: 20px 0;
  font-size: 9.7pt;
  line-height: 1.74;
  break-inside: avoid;
}
.callout b.tag { display: block; font-size: 8.8pt; text-transform: uppercase; letter-spacing: 0.05em; color: #007a5a; margin-bottom: 7px; }
.wire-bar {
  display: grid;
  border: 1.5px solid #334155;
  border-radius: 5px;
  overflow: hidden;
  margin: 18px 0 22px 0;
  font-size: 8.6pt;
  text-align: center;
  break-inside: avoid;
}
.wire-bar.hdr { grid-template-columns: 1fr 1fr 1.6fr 1.6fr 3.2fr 4fr; }
.wire-bar.start { grid-template-columns: 4fr 1fr 1fr 1.4fr 1.6fr; }
.wire-cell {
  border-right: 1px solid #94a3b8;
  padding: 10px 6px;
  background: #f8fafc;
}
.wire-cell:last-child { border-right: none; }
.wire-cell b { display: block; color: #0f172a; font-size: 9pt; }
.wire-cell span { display: block; color: #475569; font-size: 7.9pt; margin-top: 2px; }
table {
  width: 100%;
  border-collapse: collapse;
  margin: 18px 0 24px 0;
  font-size: 8.6pt;
}
thead { display: table-header-group; }
tr { break-inside: avoid; }
th, td {
  border-bottom: 1px solid #dde3ea;
  padding: 7px 8px;
  text-align: left;
  vertical-align: top;
}
th {
  background: #f1f5f9;
  color: #1e293b;
  font-weight: 700;
  border-top: 1px solid #cbd5e1;
  border-bottom: 1.5px solid #94a3b8;
}
td.r, th.r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.fsm-stack {
  display: flex;
  flex-direction: column;
  gap: 22px;
  margin: 18px 0 26px 0;
}
.fsm-card {
  border: 1px solid #d9e2ec;
  border-radius: 6px;
  padding: 12px 14px;
  text-align: center;
  background: #fff;
  break-inside: avoid;
}
.fsm-card img { width: 100%; height: auto; display: block; }
.fsm-card .cap { font-size: 9.2pt; font-weight: 600; color: #1e293b; margin-top: 8px; }
</style>
</head>
<body>

<div class="cover">
  <div class="kicker">Istanbul Technical University · BLG 337E — Principles of Computer Communications · Project 1</div>
  <h1>Protocol Specification: Reliable Data Transfer over UDP</h1>
  <p class="subtitle">Wire Format, Handshake &amp; Linger Lifecycle, Modular Sequence-Number Arithmetic, RFC 6298 Timer Estimation, Finite State Machines, Impairment Emulator Model, and Event Log Schema</p>
  <div class="meta-grid">
    <div><b>Team Members:</b><br>Osman Yahya Akıncı (150230106)<br>Süleyman Enis Otağ (150230023)</div>
    <div><b>Instructors &amp; Submission:</b><br>Prof. Dr. Abdül Halim Zaim<br>R&amp;T Assistants: Oğuz Duman, Elif Yıldırım · November 2026</div>
  </div>
</div>

<h2>1. System Architecture &amp; Transport Isolation</h2>
<p>The system implements reliable, unidirectional file transfer on top of standard POSIX UDP sockets (ISO C11 + standard C library only, zero external libraries). Three separate single-threaded OS processes communicate strictly via UDP datagrams over the loopback interface (<code>127.0.0.1</code>):</p>
<pre class="arch">sender ──[DATA/START]──▶ [A:6000] emulator [B:6001] ──[DATA/START]──▶ receiver (:7000)
       ◀─[ACK/START_ACK]─          (duplex)         ◀─[ACK/START_ACK]─</pre>
<ul>
  <li><b><code>sender</code> (client):</b> Reads the input file, executes handshake negotiation, and implements Stop-and-Wait (SW), Go-Back-N (GBN), or Selective Repeat (SR) over a single <code>pselect()</code> event loop.</li>
  <li><b><code>emulator</code> (proxy):</b> Exposes socket A (default UDP port 6000; dynamically learns the sender's source address on the first arriving datagram) and socket B (default UDP port 6001; forwards forward traffic to <code>--receiver</code>, default port 7000).</li>
  <li><b><code>receiver</code> (server):</b> Sends all <code>ACK</code> / <code>START_ACK</code> replies strictly back to emulator socket B and never learns the sender's UDP address, guaranteeing that every forward and reverse datagram traverses the impairment pipeline.</li>
</ul>

<h2>2. Binary Packet Format, Checksum &amp; Validation</h2>
<h3>2.1 Common 10-Byte Wire Header</h3>
<p>Every UDP datagram begins with a fixed <b>10-byte binary header</b> explicitly serialized field-by-field in network byte order (big-endian) inside <code>src/common/proto.c</code> (<code>pkt_encode</code> / <code>pkt_decode</code>). Raw C structs are never transmitted over the socket to prevent compiler padding or host endianness discrepancies.</p>

<div class="wire-bar hdr">
  <div class="wire-cell"><b>type (1 B)</b><span>Byte 0 · 1..4</span></div>
  <div class="wire-cell"><b>flags (1 B)</b><span>Byte 1 · RETX</span></div>
  <div class="wire-cell"><b>num (2 B)</b><span>Bytes 2–3 · seq/ack</span></div>
  <div class="wire-cell"><b>len (2 B)</b><span>Bytes 4–5 · uint16</span></div>
  <div class="wire-cell"><b>crc32 (4 B)</b><span>Bytes 6–9 · IEEE 802.3</span></div>
  <div class="wire-cell" style="background:#eff6ff;"><b>payload (len B)</b><span>Bytes 10..(10+len−1)</span></div>
</div>

<table>
  <thead><tr><th class="r">Offset</th><th class="r">Size (B)</th><th>Field</th><th>Type &amp; Encoding</th><th>Semantics &amp; Range Rules</th></tr></thead>
  <tbody>
    <tr><td class="r">0</td><td class="r">1</td><td><code>type</code></td><td><code>uint8_t</code></td><td><code>1 = DATA</code>, <code>2 = ACK</code>, <code>3 = START</code>, <code>4 = START_ACK</code>; any other value is <code>MALFORMED</code>.</td></tr>
    <tr><td class="r">1</td><td class="r">1</td><td><code>flags</code></td><td><code>uint8_t</code></td><td>Bit 0 = <code>RETX</code> (<code>0x01</code>, set by sender on retransmitted <code>DATA</code>); bits 1–7 reserved (<code>0</code>).</td></tr>
    <tr><td class="r">2</td><td class="r">2</td><td><code>num</code></td><td><code>uint16_t</code> BE</td><td>Wire sequence number (<code>DATA</code>) or acknowledgment number (<code>ACK</code>); <code>0</code> for <code>START</code>/<code>START_ACK</code>. Low <i>k</i> bits active (must satisfy <code>num &lt; 2<sup>k</sup></code>).</td></tr>
    <tr><td class="r">4</td><td class="r">2</td><td><code>len</code></td><td><code>uint16_t</code> BE</td><td>Payload length in bytes (0–65497). Baseline <code>DATA</code>: 1024 B (total datagram 1034 B); <code>START</code>: 14 B (24 B total); <code>ACK</code>/<code>START_ACK</code>: 0 B (10 B total).</td></tr>
    <tr><td class="r">6</td><td class="r">4</td><td><code>crc32</code></td><td><code>uint32_t</code> BE</td><td>IEEE 802.3 CRC-32 over entire header (with bytes 6–9 zeroed) concatenated with the payload.</td></tr>
  </tbody>
</table>

<h3>2.2 14-Byte <code>START</code> Handshake Payload</h3>
<p><code>START</code> packets carry a fixed 14-byte big-endian payload communicating transfer size and protocol parameters so both endpoints agree before any <code>DATA</code> packet flows:</p>

<div class="wire-bar start">
  <div class="wire-cell" style="background:#eff6ff;"><b>file_size (8 B)</b><span>Bytes 0–7 · uint64 BE</span></div>
  <div class="wire-cell"><b>arq (1 B)</b><span>Byte 8 · 0/1/2</span></div>
  <div class="wire-cell"><b>k (1 B)</b><span>Byte 9 · 3..8</span></div>
  <div class="wire-cell"><b>W (2 B)</b><span>Bytes 10–11 · uint16</span></div>
  <div class="wire-cell"><b>max_payload (2 B)</b><span>Bytes 12–13 · uint16</span></div>
</div>

<p>Total packets to transmit are derived deterministically as <code>total = ⌈file_size / max_payload⌉</code> (an empty 0-byte file produces <code>total = 0</code> DATA packets).</p>

<h3>2.3 Field &amp; Control-Type Justifications</h3>
<ul>
  <li><b><code>RETX</code> flag (measurement-only):</b> Because the emulator receives retransmitted copies carrying the exact same wire sequence number as originals, it cannot distinguish fresh transmissions from retransmissions from headers alone. Since link utilization strictly measures first-time forward transmission occupancy, the sender tags retransmitted <code>DATA</code> frames with bit 0. Neither endpoint reads or alters protocol state based on <code>RETX</code>.</li>
  <li><b><code>START</code> / <code>START_ACK</code> handshake:</b> Because sequence numbers wrap modulo 2<sup><i>k</i></sup> (e.g., 256 packets over 128 numbers at <i>k</i>=7), the receiver cannot deduce EOF from sequence numbers alone. <code>START</code> reliably communicates <code>file_size</code> and verifies parameter symmetry (<code>arq</code>, <code>k</code>, <code>W</code>, <code>max_payload</code>), failing loudly with <code>CONFIG_MISMATCH</code> (exit 1) rather than silently corrupting output files.</li>
</ul>

<h3>2.4 CRC-32 Error Detection &amp; 4-Step Validation Order</h3>
<p>The emulator corrupts datagrams above UDP at the application layer, bypassing OS UDP checksum verification. The protocol therefore implements IEEE 802.3 CRC-32 from scratch (table-driven, reflected polynomial <code>0xEDB88320</code>, initial/final XOR <code>0xFFFFFFFF</code>; unit-tested against <code>CRC("123456789") = 0xCBF43926</code> and every single-bit flip across all 8,272 bits of a 1034 B frame). Every received datagram passes four ordered checks:</p>
<ol>
  <li><b>Minimum size:</b> Reject as <code>MALFORMED</code> if UDP datagram length <code>size &lt; 10</code>.</li>
  <li><b>Length consistency:</b> Extract header <code>len</code> and reject as <code>MALFORMED</code> if <code>len != size &minus; 10</code>.</li>
  <li><b>CRC-32 verification:</b> Zero bytes 6–9 in a temporary copy, compute CRC-32 over header + payload, and reject as <code>CORRUPT</code> on mismatch.</li>
  <li><b>Semantic header bounds:</b> Verify valid <code>type &isin; {1, 2, 3, 4}</code> and <code>num &lt; 2<sup>k</sup></code>; otherwise drop as <code>MALFORMED</code>.</li>
</ol>
<p>Corrupted or malformed frames are <b>never acknowledged</b>; recovery relies on sender timeouts.</p>

<h2>3. Connection Lifecycle &amp; Termination Semantics</h2>
<ol>
  <li><b>Handshake phase:</b> The sender transmits <code>START</code> and starts a single handshake timer initialized to <code>rto_init = 1000 ms</code>, doubling RTO on each timeout up to <code>--max-retries</code> (exit 2, <code>FAIL</code> if exceeded). The receiver responds to <i>every</i> valid <code>START</code> (including duplicates arriving during data transfer) with <code>START_ACK</code>.</li>
  <li><b>Handshake isolation from RTO:</b> <b>No RTT sample is recorded from the handshake</b>, and RTO is reset to <code>rto_init</code> upon entering the data phase. A tiny handshake RTT (~40 ms) would otherwise seed an artificially tight RTO and trigger spurious timeouts while large initial windows ramp up queue depth.</li>
  <li><b>Data transfer &amp; completion metric boundary:</b> Transfer completion time <i>T</i> begins at the sender's very first <code>DATA</code> send (<code>SEND</code>) and ends at the <code>ACK_RECV</code> event that advances <code>base == total</code> (excluding handshake duration).</li>
  <li><b>Sender termination:</b> Exits <code>0</code> (<code>DONE</code>) once <code>base == total</code>. If any packet (GBN: window <code>base</code>) hits <code>--max-retries</code> consecutive timeouts, the sender logs <code>FAIL</code> and exits <code>2</code>.</li>
  <li><b>Receiver <code>LINGER</code> &amp; <code>idle_timeout</code>:</b> Upon assembling all <code>total</code> packets, the receiver writes the output file and enters <code>LINGER</code> for <code>--linger-ms 3000 ms</code>, re-ACKing late <code>DATA</code> retransmissions and answering stray <code>START</code> frames so a lost final ACK cannot trap the sender in retries before exiting <code>0</code>. Prior to completion, if no valid datagram arrives for <code>--idle-timeout-ms</code> (default <b>150,000 ms</b> &gt; <code>rto_max = 60,000 ms</code>), the receiver writes any contiguous/partial buffer, logs <code>FAIL</code>, and exits <code>2</code>.</li>
</ol>

<h2>4. Modular Sequence Numbers &amp; ARQ Window Bounds</h2>
<p>Both endpoints track monotonically increasing <b>absolute</b> <code>uint32_t</code> indices internally while masking wire headers modulo <code>M = 2<sup>k</sup></code> (<code>3 &le; k &le; 8</code>). All modular window comparisons evaluate one helper:</p>
<div class="eq">
  fwd(a, b) = (a + M &minus; (b mod M)) mod M &nbsp;&nbsp; (forward circular distance from b to wire seq a &isin; [0, M&minus;1])
</div>

<table>
  <thead><tr><th>Role &amp; Protocol</th><th>Incoming Event</th><th>Modular Classification &amp; State Action</th></tr></thead>
  <tbody>
    <tr><td><b>SR Sender</b></td><td><code>ACK a</code></td><td>Compute <code>off = fwd(a, base)</code>. If <code>off &lt; nextseq &minus; base</code>, mark packet <code>n = base + off</code> ACKed (sample RTT if never retransmitted) and advance <code>base</code> across contiguous ACKed packets; else log <code>ACK_IGNORED</code>.</td></tr>
    <tr><td><b>GBN Sender</b></td><td><code>ACK a</code></td><td>Compute <code>off = fwd(a, base)</code>. If <code>off &lt; nextseq &minus; base</code>, cumulative ACK acknowledges all packets <code>&le; base + off</code>; take one RTT sample for <code>n = base + off</code> if never retransmitted, set <code>base = base + off + 1</code>, restart/stop base timer.</td></tr>
    <tr><td><b>SR Receiver</b></td><td><code>DATA s</code></td><td><b>Check current window first:</b> <code>off = fwd(s, rcv_base)</code>. If <code>off &lt; W</code> and <code>rcv_base + off &lt; total</code>, buffer at offset <code>(rcv_base + off)&middot;max_payload</code>, send <code>ACK s</code>, advance <code>rcv_base</code> over contiguous arrivals. Else <code>back = fwd(rcv_base, s)</code>; if <code>1 &le; back &le; W</code> and <code>back &le; rcv_base</code>, send duplicate <code>ACK s</code>, drop data.</td></tr>
    <tr><td><b>GBN Receiver</b></td><td><code>DATA s</code></td><td>Accept strictly if <code>s == (expected mod M)</code> and <code>expected &lt; total</code>: write to offset <code>expected&middot;max_payload</code>, increment <code>expected</code>, send <code>ACK ((expected &minus; 1) mod M)</code>. Otherwise discard and re-ACK <code>(expected &minus; 1) mod M</code> if <code>expected &gt; 0</code>.</td></tr>
    <tr><td><b>Stop-and-Wait</b></td><td><code>DATA / ACK</code></td><td>Executes the Selective Repeat engine with window size forced to <code>W = 1</code> (<code>arq=sw</code> in logs).</td></tr>
  </tbody>
</table>

<h3>4.1 Window-Size Aliasing Theorem &amp; Unclamped Design</h3>
<p>Suppose the sender holds active window <code>[b, b + W)</code>, all <i>W</i> packets arrive cleanly so the receiver advances to <code>b + W</code> (GBN) or <code>[b + W, b + 2W)</code> (SR), and <b>all <i>W</i> ACKs are dropped</b>. The sender retransmits wire sequence numbers <code>b mod M, &hellip;, (b + W &minus; 1) mod M</code>:</p>
<ul>
  <li><b>Go-Back-N bound:</b> Receiver expects only <code>(b + W) mod M</code>. Retransmitted numbers avoid colliding with <code>(b + W) mod M</code> iff <code>W &not;&equiv; 0 (mod M)</code> across offsets <code>1..W</code>, i.e., <b><code>W &le; 2<sup>k</sup> &minus; 1</code></b>. At <code>W = 2<sup>k</sup></code>, retransmitted packet <code>b</code> aliases to <code>b + 2<sup>k</sup></code>.</li>
  <li><b>Selective Repeat bound:</b> Old window <code>[b, b + W)</code> and new window <code>[b + W, b + 2W)</code> span <code>2W</code> consecutive integers; they remain distinct modulo <i>M</i> iff <code>2W &le; M</code>, i.e., <b><code>W &le; 2<sup>k&minus;1</sup></code></b>. At <code>W = 2<sup>k&minus;1</sup> + 1</code>, packet <code>b</code> aliases to <code>b + M</code> inside the new window.</li>
</ul>

<table>
  <thead><tr><th class="r"><i>k</i> bits</th><th class="r">Space <i>M</i> = 2<sup><i>k</i></sup></th><th class="r">GBN Safe Limit (2<sup><i>k</i></sup>&minus;1)</th><th class="r">SR Safe Limit (2<sup><i>k</i>&minus;1</sup>)</th><th>First Failing <i>W</i> (GBN / SR)</th></tr></thead>
  <tbody>
    <tr><td class="r">3</td><td class="r">8</td><td class="r">7</td><td class="r">4</td><td>8 / 5</td></tr>
    <tr><td class="r">4</td><td class="r">16</td><td class="r">15</td><td class="r">8</td><td>16 / 9</td></tr>
    <tr><td class="r">7 (baseline)</td><td class="r">128</td><td class="r">127</td><td class="r">64</td><td>128 / 65</td></tr>
    <tr><td class="r">8</td><td class="r">256</td><td class="r">255</td><td class="r">128</td><td>256 / 129</td></tr>
  </tbody>
</table>

<p><b>Permissive <i>W</i> &amp; check ordering:</b> CLI parsing intentionally permits <code>1 &le; W &le; 2<sup>k</sup></code> (emitting a warning above theoretical bounds) so out-of-bounds aliasing can be reproduced and verified. In SR's receiver, checking the current window <i>before</i> the old window ensures invalid windows trigger textbook data corruption (wrong file buffer offset, detected by SHA-256) instead of stalling silently.</p>

<h2>5. ACK Semantics, Single-Threaded Timers &amp; Adaptive RTO</h2>
<p>The sender operates inside one single-threaded <code>pselect()</code> loop parameterized by the earliest active timer deadline: each tick (1) sends new packets while <code>nextseq &lt; min(base + W, total)</code>, (2) drains all readable ACKs, and (3) fires expired timeouts.</p>

<table>
  <thead><tr><th>Protocol</th><th>ACK Type</th><th>Timer Model</th><th>Timeout &amp; Backoff Behavior</th></tr></thead>
  <tbody>
    <tr><td><b>SW</b></td><td>Individual</td><td>Single deadline (active packet)</td><td>Retransmit packet <code>base</code>; double RTO (<code>RTO &larr; min(2&middot;RTO, rto_max)</code>).</td></tr>
    <tr><td><b>GBN</b></td><td>Cumulative</td><td>One shared timer for <code>base</code> (reset when <code>base</code> advances)</td><td>Retransmit entire window <code>[base, nextseq)</code>; double RTO once per timeout event.</td></tr>
    <tr><td><b>SR</b></td><td>Individual (OOO buffered)</td><td>Independent deadline per packet (<code>send_time + RTO</code>)</td><td>Retransmit only expired packet <code>n</code>; double RTO <b>only if <code>n == base</code></b> (prevents 2<sup><i>W</i></sup> explosion on queued burst timeouts).</td></tr>
  </tbody>
</table>

<p>Retransmission timeouts implement RFC 6298 with <code>&alpha; = 1/8</code>, <code>&beta; = 1/4</code>, <code>K = 4</code>, clock granularity <code>G = 1 &mu;s</code> (<code>CLOCK_MONOTONIC</code>), <code>rto_init = 1000 ms</code>, <code>rto_min = 200 ms</code>, and <code>rto_max = 60,000 ms</code>:</p>
<div class="eq">
  First RTT sample <i>R</i>: &nbsp; SRTT = <i>R</i>, &nbsp;&nbsp; RTTVAR = <i>R</i> / 2<br>
  Subsequent samples: &nbsp; RTTVAR &larr; (1&minus;&beta;)&middot;RTTVAR + &beta;&middot;|SRTT &minus; <i>R</i>|, &nbsp;&nbsp; SRTT &larr; (1&minus;&alpha;)&middot;SRTT + &alpha;&middot;<i>R</i><br>
  RTO = clamp(SRTT + max(<i>G</i>, 4&middot;RTTVAR), rto_min, rto_max) &nbsp;&nbsp;|&nbsp;&nbsp; Backoff: RTO &larr; min(2&middot;RTO, rto_max)
</div>

<div class="callout">
  <b class="tag">RFC 6298 &amp; Karn Tuning Choices</b>
  <b>1. Karn's Rule:</b> Retransmitted packets never produce RTT samples because ACKs cannot disambiguate original vs. retx transmission times.<br>
  <b>2. <code>rto_min = 200 ms</code> (Linux <code>TCP_RTO_MIN</code>):</b> Avoids masking adaptive SRTT tracking at the 48.35 ms baseline RTT.<br>
  <b>3. Backoff reset on progress (<code>--backoff-reset 1</code>, default):</b> Under pure RFC 6298 (<code>--backoff-reset 0</code>), a GBN timeout flags all in-flight frames as retransmissions, starving Karn sampling under heavy loss and latching RTO at 60 s. Canceling backoff when an ACK advances <code>base</code> leaves Karn RTT sampling intact while keeping GBN responsive.
</div>

<h2>6. Finite State Machine Diagrams</h2>
<p>All six endpoint state machines (SW, GBN, and SR — sender and receiver) follow exact guards and transition labels aligned with the C implementation and structured event logs:</p>
<div class="fsm-stack">
  <div class="fsm-card"><img src="figures/fsm/sender_sw.png" alt="Sender SW FSM"><div class="cap">Figure 1a. Sender FSM — Stop-and-Wait (W = 1)</div></div>
  <div class="fsm-card"><img src="figures/fsm/receiver_sw.png" alt="Receiver SW FSM"><div class="cap">Figure 1b. Receiver FSM — Stop-and-Wait (W = 1)</div></div>
  <div class="fsm-card"><img src="figures/fsm/sender_gbn.png" alt="Sender GBN FSM"><div class="cap">Figure 2a. Sender FSM — Go-Back-N</div></div>
  <div class="fsm-card"><img src="figures/fsm/receiver_gbn.png" alt="Receiver GBN FSM"><div class="cap">Figure 2b. Receiver FSM — Go-Back-N</div></div>
  <div class="fsm-card"><img src="figures/fsm/sender_sr.png" alt="Sender SR FSM"><div class="cap">Figure 3a. Sender FSM — Selective Repeat</div></div>
  <div class="fsm-card"><img src="figures/fsm/receiver_sr.png" alt="Receiver SR FSM"><div class="cap">Figure 3b. Receiver FSM — Selective Repeat</div></div>
</div>

<h2>7. Impairment Emulator Model &amp; Determinism</h2>
<p>The emulator maintains independent full-duplex forward (<code>fwd</code>) and reverse (<code>rev</code>) pipelines. Every arriving datagram passes seven ordered stages:</p>
<ol>
  <li><b>Per-packet scenario rules:</b> Deterministic triggers (<code>rule &lt;drop|corrupt|dup|delay&gt; &lt;DATA|ACK|...&gt; idx=A[-B]</code>) match type-specific arrival indices <code>tidx</code>; matching a rule skips probabilistic stages 2–5.</li>
  <li><b>Probabilistic loss:</b> Drops <code>DATA</code> with <code>loss_data</code> and <code>ACK</code> with <code>loss_ack</code> (<code>START</code>/<code>START_ACK</code> exempt from random drop).</li>
  <li><b>Single-bit corruption:</b> Logs type/seq before flipping one random bit across all datagram bytes with probability <code>corrupt</code>.</li>
  <li><b>Duplication:</b> Enqueues a second identical datagram immediately behind the original with probability <code>duplicate</code> (consuming link serialization time).</li>
  <li><b>Reordering hold:</b> Holds one packet with probability <code>reorder</code> until the next same-direction packet passes stages 1–4, or releases after <code>reorder_hold_max_ms = 100 ms</code>.</li>
  <li><b>FIFO link serialization queue:</b> Capacity <code>queue_cap = 128</code> packets per direction (tail-drop <code>qfull</code> when full). Timing uses UDP-payload size <i>L</i> (1034 B DATA, 10 B ACK; IP/UDP headers excluded): <code>tx_start = max(arrival, last_tx_end)</code>, <code>tx_end = tx_start + L&middot;8 / R</code>.</li>
  <li><b>Propagation delay &amp; order-preserving jitter:</b> <code>deliver_at = tx_end + delay + U(&minus;j, +j)</code>, clamped via <code>deliver_at = max(deliver_at, last_deliver_at)</code> so jitter never causes out-of-order delivery.</li>
</ol>
<p><b>Scheduling &amp; Deterministic PRNG:</b> Pending deliveries sit in a min-heap keyed by <code>deliver_at</code>; the main loop sleeps until <code>--spin-us</code> before the deadline (200 &mu;s Linux, 1 ms macOS with 2 ms sleep slicing) and busy-polls to eliminate OS timer slack. Randomness seeds a counter-based <code>splitmix64(seed &oplus; (d &laquo; 56) &oplus; i)</code> generator drawing six fixed random decisions per arrival index <i>i</i>, preserving identical impairment sequences across timing shifts.</p>

<h2>8. Event Log Schema &amp; Known Design Constraints</h2>
<p>All three processes emit header lines prefixed by <code>#</code> followed by 10-column CSV event records tied to the shared host <code>CLOCK_MONOTONIC</code> clock (in &mu;s):</p>
<div class="eq" style="font-family: Consolas, monospace; font-size: 9.2pt; line-height: 1.55;">
  t_us, prog, event, dir, type, seq, abs, plen, bytes, info
</div>
<table>
  <thead><tr><th>Process</th><th>Key Events</th><th>Diagnostic / Metric Role</th></tr></thead>
  <tbody>
    <tr><td><b>Sender (<code>S</code>)</b></td><td><code>START_SEND</code>, <code>START_RETX</code>, <code>START_ACK_RECV</code>, <code>SEND</code>, <code>RETX</code>, <code>TIMEOUT</code>, <code>ACK_RECV</code>, <code>ACK_IGNORED</code>, <code>ACK_CORRUPT</code>, <code>RTT</code>, <code>DONE</code>, <code>FAIL</code></td><td><code>SEND</code>..<code>ACK_RECV(base==total)</code> bounds <i>T</i>; <code>tx=N</code> joins 1-to-1 with emulator <code>IN tidx=N</code>; <code>RTT</code> records <code>r</code>, <code>srtt</code>, <code>rttvar</code>, <code>rto_raw</code>, <code>rto</code>.</td></tr>
    <tr><td><b>Receiver (<code>R</code>)</b></td><td><code>START_RECV</code>, <code>START_ACK_SEND</code>, <code>CONFIG_MISMATCH</code>, <code>RECV_NEW</code>, <code>RECV_DUP</code>, <code>DISCARD</code>, <code>CORRUPT</code>, <code>MALFORMED</code>, <code>ACK_SEND</code>, <code>DELIVER</code>, <code>DONE</code>, <code>LINGER_END</code>, <code>FAIL</code></td><td>Captures aliasing (<code>RECV_NEW</code> at stale <code>abs</code>), GBN discards (<code>out_of_order</code>), CRC drops, and parameter mismatches.</td></tr>
    <tr><td><b>Emulator (<code>E</code>)</b></td><td><code>PEER</code>, <code>IN</code>, <code>DROP</code>, <code>CORRUPT</code>, <code>DUP</code>, <code>HOLD</code>, <code>RELEASE</code>, <code>DELAY_RULE</code>, <code>SCHED</code>, <code>OUT</code>, <code>EXIT</code></td><td><code>SCHED(dir=fwd, type=DATA, retx=0, copy=0)</code> gives link utilization; <code>OUT.late_us</code> audits timer precision.</td></tr>
  </tbody>
</table>

<ul>
  <li><b>Known scope boundaries:</b> One unidirectional transfer per receiver lifetime; one dynamically learned sender on emulator socket A; bounded <code>100 ms</code> reorder hold; no fast retransmit (loss repair solely via RTO); POSIX/Linux C11 target (also builds on macOS for development).</li>
</ul>

</body>
</html>
"""


def build_tex():
    return r"""\documentclass[11pt,a4paper]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[margin=25mm]{geometry}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{tabularx}
\usepackage{float}
\usepackage{xcolor}
\usepackage{caption}
\usepackage{subcaption}
\usepackage{setspace}
\usepackage{microtype}
\usepackage{titlesec}
\usepackage{enumitem}
\usepackage{xurl}
\usepackage[hidelinks]{hyperref}

\urlstyle{tt}
\setstretch{1.32}
\setlength{\parskip}{11pt plus 2pt minus 1pt}
\setlength{\parindent}{0pt}
\sloppy
\setlength{\emergencystretch}{4em}

\titlespacing*{\section}{0pt}{26pt plus 5pt minus 2pt}{12pt plus 3pt}
\titlespacing*{\subsection}{0pt}{20pt plus 4pt minus 2pt}{9pt plus 2pt}
\setlist{itemsep=8pt, parsep=3pt, topsep=11pt, leftmargin=1.8em}

\renewcommand{\arraystretch}{1.40}
\setlength{\intextsep}{22pt plus 4pt minus 4pt}
\setlength{\textfloatsep}{22pt plus 4pt minus 4pt}
\captionsetup{skip=10pt, font=small}

\AtBeginDocument{%
  \setlength{\abovedisplayskip}{18pt plus 4pt minus 2pt}%
  \setlength{\belowdisplayskip}{18pt plus 4pt minus 2pt}%
  \setlength{\abovedisplayshortskip}{14pt plus 3pt minus 2pt}%
  \setlength{\belowdisplayshortskip}{14pt plus 3pt minus 2pt}%
  \setlength{\jot}{10pt}%
}

\definecolor{ituBlue}{HTML}{0072B2}

\title{\textbf{\textcolor{ituBlue}{BLG 337E -- Principles of Computer Communications}}\\[4pt]
\Large Project 1: Protocol Specification}
\author{Osman Yahya Ak{\i}nc{\i} (150230106) \quad \& \quad S\"uleyman Enis Ota\u{g} (150230023)\\[4pt]
\small Instructors: Prof.\ Dr.\ Abd\"ul Halim Zaim \quad|\quad R\&T Assistants: O\u{g}uz Duman, Elif Y{\i}ld{\i}r{\i}m}
\date{November 2026}

\begin{document}
\maketitle

\section{System Architecture \& Transport Isolation}
The protocol implements reliable, unidirectional file transfer over unreliable POSIX UDP sockets using ISO C11 and the standard C library only (no third-party libraries). Three independent single-threaded processes communicate strictly via UDP datagrams across the loopback interface (\texttt{127.0.0.1}):

\begin{itemize}
  \item \textbf{\texttt{sender} (client):} Reads the source file, performs handshake negotiation, and runs Stop-and-Wait (SW), Go-Back-N (GBN), or Selective Repeat (SR) inside a single \texttt{pselect()} event loop.
  \item \textbf{\texttt{emulator} (full-duplex channel proxy):} Exposes socket A (default port 6000; dynamically learns the sender's address from the first incoming datagram) and socket B (default port 6001; forwards forward-path datagrams to \nolinkurl{--receiver}, default port 7000).
  \item \textbf{\texttt{receiver} (server):} Sends all \texttt{ACK} and \nolinkurl{START_ACK} replies exclusively to socket B and never learns the sender's UDP address, guaranteeing that every packet traverses the impairment model.
\end{itemize}

\section{Binary Packet Format, Checksum \& Validation}
\subsection{Common 10-Byte Wire Header}
Every UDP datagram starts with a fixed 10-byte binary header serialized field-by-field in network byte order (big-endian) inside \nolinkurl{src/common/proto.c} (\nolinkurl{pkt_encode} / \nolinkurl{pkt_decode}). Raw C structs are never transmitted on the wire, preventing compiler padding and endianness hazards.

\begin{table}[H]
\centering\small
\begin{tabularx}{\textwidth}{@{}rrllX@{}}
\toprule
Offset & Size (B) & Field & Type & Semantics \& Range Rules \\
\midrule
0 & 1 & \texttt{type} & \texttt{uint8\_t} & $1=\texttt{DATA}$, $2=\texttt{ACK}$, $3=\texttt{START}$, $4=\texttt{START\_ACK}$; invalid types fail validation. \\
1 & 1 & \texttt{flags} & \texttt{uint8\_t} & Bit 0 = \texttt{RETX} (\texttt{0x01}, set on retransmitted \texttt{DATA}); bits 1--7 reserved (\texttt{0}). \\
2 & 2 & \texttt{num} & \texttt{uint16\_t} BE & Wire seq (\texttt{DATA}) or ack (\texttt{ACK}); \texttt{0} for control frames. Active low $k$ bits ($\text{num} < 2^k$). \\
4 & 2 & \texttt{len} & \texttt{uint16\_t} BE & Payload bytes (0--65497). Baseline \texttt{DATA}: 1024 B (1034 B frame); \texttt{START}: 14 B; \texttt{ACK}: 0 B. \\
6 & 4 & \texttt{crc32} & \texttt{uint32\_t} BE & IEEE 802.3 CRC-32 over header (bytes 6--9 zeroed) + payload. \\
\bottomrule
\end{tabularx}
\end{table}

\subsection{14-Byte \texttt{START} Handshake Payload}
Control packet \texttt{START} transfers transfer length and sender parameters in big-endian byte order:

\begin{table}[H]
\centering\small
\begin{tabularx}{\textwidth}{@{}rrllX@{}}
\toprule
Offset & Size (B) & Field & Type & Meaning \\
\midrule
0 & 8 & \nolinkurl{file_size} & \texttt{uint64\_t} BE & Total payload bytes in source file; $\text{total} = \lceil \text{file\_size} / \text{max\_payload} \rceil$. \\
8 & 1 & \texttt{arq} & \texttt{uint8\_t} & Protocol mode ($0=\text{SW}$, $1=\text{GBN}$, $2=\text{SR}$). \\
9 & 1 & \texttt{k} & \texttt{uint8\_t} & Sequence-number bit width ($3 \le k \le 8$, $M = 2^k$). \\
10 & 2 & \texttt{W} & \texttt{uint16\_t} BE & Configured sender window size ($1 \le W \le 2^k$). \\
12 & 2 & \nolinkurl{max_payload} & \texttt{uint16\_t} BE & Maximum bytes per \texttt{DATA} payload (baseline 1024 B). \\
\bottomrule
\end{tabularx}
\end{table}

\subsection{Control Justifications, CRC-32 \& Validation Order}
\begin{itemize}
  \item \textbf{Justification of \texttt{RETX} flag:} Measurement-only metadata. The emulator requires a wire marker to separate fresh \texttt{DATA} transmissions from retransmissions when computing link utilization; both protocol endpoints ignore this bit.
  \item \textbf{Justification of \texttt{START} / \nolinkurl{START_ACK}:} Because wire numbers wrap modulo $2^k$ (256 packets over 128 numbers at $k=7$), the receiver cannot infer file completion from sequence numbers alone. \texttt{START} reliably delivers \nolinkurl{file_size} and configuration under backoff timers, failing loudly with \nolinkurl{CONFIG_MISMATCH} (exit 1) on parameter mismatch.
  \item \textbf{IEEE 802.3 CRC-32 \& 4-Step Validation:} The emulator flips bits above UDP (bypassing UDP's OS checksum), so we implement table-driven IEEE 802.3 CRC-32 (reflected \texttt{0xEDB88320}, verified against \texttt{CRC("123456789") = 0xCBF43926} and all 8,272 single-bit flips of a 1034 B packet). Incoming datagrams are validated strictly in order: (1) $\text{size} \ge 10$, (2) $\text{len} = \text{size} - 10$, (3) CRC-32 match, (4) known \texttt{type} and $\text{num} < 2^k$. Failed frames are dropped silently without acknowledgment.
\end{itemize}

\section{Connection Lifecycle \& Termination Semantics}
\begin{enumerate}
  \item \textbf{Handshake phase:} The sender transmits \texttt{START} with RTO initialized to $\text{rto\_init} = 1000\text{ ms}$, doubling RTO on timeout up to \texttt{-{}-max-retries} (logging \texttt{FAIL} and exiting 2 if exceeded). The receiver replies to every valid \texttt{START} (including late duplicates) with \nolinkurl{START_ACK}.
  \item \textbf{Handshake isolation:} No RTT sample is taken during the handshake, and RTO resets to \nolinkurl{rto_init} before the first data packet is sent. Sampling the empty-queue handshake would seed an overly tight timer and induce premature timeouts across large initial windows.
  \item \textbf{Data transfer \& measurement boundaries:} Completion time $T$ runs from the sender's first \texttt{DATA} \texttt{SEND} event to the \nolinkurl{ACK_RECV} event that advances $\text{base} = \text{total}$.
  \item \textbf{Sender termination:} Logs \texttt{DONE} and exits 0 when $\text{base} = \text{total}$, or logs \texttt{FAIL} and exits 2 after \texttt{-{}-max-retries} consecutive timeouts on a single packet.
  \item \textbf{Receiver \texttt{LINGER} \& \nolinkurl{idle_timeout}:} After delivering all packets, the receiver writes the file and enters \texttt{LINGER} (\texttt{-{}-linger-ms 3000}) to re-ACK retransmitted \texttt{DATA} or stray \texttt{START} frames before exiting 0. During data reception, inactivity exceeding \texttt{-{}-idle-timeout-ms} (default $150\text{ s} > \text{rto\_max} = 60\text{ s}$) writes any partial buffer, logs \texttt{FAIL}, and exits 2.
\end{enumerate}

\section{Sequence Numbers \& Window-Size Bounds}
Both endpoints track absolute \nolinkurl{uint32_t} packet indices internally while reducing wire fields via $\text{abs} \bmod M$ ($M = 2^k$, $3 \le k \le 8$). Modular distances use a single helper:
\begin{equation}
\text{fwd}(a, b) = \left(a + M - (b \bmod M)\right) \bmod M.
\end{equation}

\begin{table}[H]
\centering\small
\begin{tabularx}{\textwidth}{@{}llX@{}}
\toprule
Endpoint & Event & Modular Processing Rule \\
\midrule
SR Sender & \texttt{ACK} $a$ & $\text{off} = \text{fwd}(a, \text{base})$. If $\text{off} < \text{nextseq} - \text{base}$, mark $n = \text{base} + \text{off}$ ACKed, sample RTT if never retx, advance \texttt{base} over contiguous ACKed packets; else log \nolinkurl{ACK_IGNORED}. \\
GBN Sender & \texttt{ACK} $a$ & $\text{off} = \text{fwd}(a, \text{base})$. If $\text{off} < \text{nextseq} - \text{base}$, cumulatively ACK all packets $\le \text{base} + \text{off}$, sample RTT for $n = \text{base} + \text{off}$ if never retx, set $\text{base} = \text{base} + \text{off} + 1$, restart/stop base timer. \\
SR Receiver & \texttt{DATA} $s$ & Check current window first: $\text{off} = \text{fwd}(s, \text{rcv\_base})$. If $\text{off} < W$ and $\text{rcv\_base} + \text{off} < \text{total}$, store at byte offset $(\text{rcv\_base}+\text{off})\cdot\text{max\_payload}$, send \texttt{ACK} $s$, slide \nolinkurl{rcv_base}. Else if $1 \le \text{fwd}(\text{rcv\_base}, s) \le W$, send duplicate \texttt{ACK} $s$ and drop data. \\
GBN Receiver & \texttt{DATA} $s$ & Accept iff $s = (\text{expected} \bmod M)$ and $\text{expected} < \text{total}$: store, increment \texttt{expected}, ACK $(\text{expected}-1)\bmod M$. Otherwise discard and re-ACK $(\text{expected}-1)\bmod M$ if $\text{expected} > 0$. \\
Stop-and-Wait & \texttt{DATA}/\texttt{ACK} & Executes the SR path with window clamped to $W=1$ (\texttt{arq=sw} in logs). \\
\bottomrule
\end{tabularx}
\end{table}

\subsection{Theorem: Safe Window Limits (\texorpdfstring{$2^k - 1$ and $2^{k-1}$}{GBN and SR})}
Let the sender's active window be $[b, b + W)$. Suppose all $W$ packets reach the receiver (advancing its state to $b+W$ in GBN or $[b+W, b+2W)$ in SR) while all $W$ ACKs are lost, forcing retransmission of $b \bmod M, \dots, (b+W-1)\bmod M$:
\begin{itemize}
  \item \textbf{Go-Back-N (\boldmath$W \le 2^k - 1$):} The receiver accepts only $(b+W)\bmod M$. Retransmissions avoid aliasing onto $(b+W)\bmod M$ iff $W \not\equiv 0 \pmod{M}$ for all offsets $1..W$, i.e., $W \le 2^k - 1$. At $W = 2^k$, packet $b$ aliases to $b + 2^k$.
  \item \textbf{Selective Repeat (\boldmath$W \le 2^{k-1}$):} Old window $[b, b+W)$ and new window $[b+W, b+2W)$ form $2W$ consecutive integers, distinct modulo $M$ iff $2W \le M \iff W \le 2^{k-1}$. At $W = 2^{k-1}+1$, packet $b$ aliases to $b+M$ inside the new window.
\end{itemize}

\begin{table}[H]
\centering\small
\begin{tabular}{@{}rrrrl@{}}
\toprule
$k$ bits & Space $M = 2^k$ & GBN Safe Max ($2^k - 1$) & SR Safe Max ($2^{k-1}$) & First Failing $W$ (GBN / SR) \\
\midrule
3 & 8 & 7 & 4 & 8 / 5 \\
4 & 16 & 15 & 8 & 16 / 9 \\
7 (baseline) & 128 & 127 & 64 & 128 / 65 \\
8 & 256 & 255 & 128 & 256 / 129 \\
\bottomrule
\end{tabular}
\end{table}

Window sizes $1 \le W \le 2^k$ are permitted (with a warning above safe limits) and the SR receiver evaluates the current window \emph{before} the old window so overflowing windows reproduce textbook file-offset corruption rather than stalling.

\section{ACK Semantics, Timers \& Adaptive RTO (RFC 6298)}
The sender runs a single-threaded \texttt{pselect()} loop driven by the earliest outstanding timer deadline. Every iteration transmits ready frames up to $W$, processes incoming ACKs, and fires expired deadlines:
\begin{itemize}
  \item \textbf{SW / GBN:} Single timer for \texttt{base} (GBN restarts whenever \texttt{base} advances; timeout resends all of $[\text{base}, \text{nextseq})$ and doubles RTO once).
  \item \textbf{SR:} Per-packet deadline ($\text{send\_time} + \text{RTO}$); timeout resends only packet $n$, and RTO doubles \emph{only if $n = \text{base}$}, preventing $2^W$ explosion when a full burst times out together.
\end{itemize}

Adaptive timeouts follow RFC 6298 ($\alpha = 1/8$, $\beta = 1/4$, $K = 4$, $G = 1\,\mu\text{s}$ via \nolinkurl{CLOCK_MONOTONIC}, $\text{rto\_init} = 1000\text{ ms}$, $\text{rto\_min} = 200\text{ ms}$, $\text{rto\_max} = 60{,}000\text{ ms}$):
\begin{align}
\text{First sample } R: \quad \text{SRTT} &= R, \qquad \text{RTTVAR} = \frac{R}{2}, \\
\text{RTTVAR} &\leftarrow (1-\beta)\,\text{RTTVAR} + \beta\,|\text{SRTT} - R|, \\
\text{SRTT} &\leftarrow (1-\alpha)\,\text{SRTT} + \alpha\,R, \\
\text{RTO} &= \text{clamp}\!\left(\text{SRTT} + \max(G,\, 4\,\text{RTTVAR}),\; \text{rto\_min},\; \text{rto\_max}\right), \\
\text{RTO}_{\text{backoff}} &\leftarrow \min\!\left(2\,\text{RTO},\; \text{rto\_max}\right).
\end{align}

\textbf{Karn's Rule \& Backoff Tuning:} Retransmissions never yield RTT samples. Setting $\text{rto\_min} = 200\text{ ms}$ (matching Linux \nolinkurl{TCP_RTO_MIN}) preserves adaptive tracking on the $48.35\text{ ms}$ baseline RTT. Default \texttt{-{}-backoff-reset 1} clears exponential backoff whenever an ACK advances \texttt{base} (keeping Karn RTT sampling strictly unchanged), preventing 60 s timer lockups observed under pure RFC 6298 (\texttt{-{}-backoff-reset 0}) in 10\% loss GBN.

\section{Finite State Machine Diagrams}
Figures 1--3 present the complete sender and receiver state machines for Stop-and-Wait, Go-Back-N, and Selective Repeat. Multi-branch self-loops are organized into numbered callout panels above their corresponding states.

\begin{figure}[H]
  \centering
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/sender_sw.pdf}\caption{Sender -- Stop-and-Wait ($W=1$)}\end{subfigure}\\[12pt]
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/receiver_sw.pdf}\caption{Receiver -- Stop-and-Wait ($W=1$)}\end{subfigure}
  \caption{Stop-and-Wait sender and receiver finite state machines.}
\end{figure}

\begin{figure}[H]
  \centering
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/sender_gbn.pdf}\caption{Sender -- Go-Back-N}\end{subfigure}\\[12pt]
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/receiver_gbn.pdf}\caption{Receiver -- Go-Back-N}\end{subfigure}
  \caption{Go-Back-N sender and receiver finite state machines.}
\end{figure}

\begin{figure}[H]
  \centering
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/sender_sr.pdf}\caption{Sender -- Selective Repeat}\end{subfigure}\\[12pt]
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/receiver_sr.pdf}\caption{Receiver -- Selective Repeat}\end{subfigure}
  \caption{Selective Repeat sender and receiver finite state machines.}
\end{figure}

\section{Impairment Emulator Model \& Determinism}
Forward (\texttt{fwd}) and reverse (\texttt{rev}) links operate independently across seven ordered processing stages per incoming datagram:
\begin{enumerate}
  \item \textbf{Per-packet scenario rules:} Deterministic rules matching type-specific index \texttt{tidx} bypass stages 2--5.
  \item \textbf{Loss:} Drops \texttt{DATA} with probability \nolinkurl{loss_data} and \texttt{ACK} with \nolinkurl{loss_ack} (\texttt{START}/\nolinkurl{START_ACK} exempt from probabilistic loss).
  \item \textbf{Single-bit corruption:} Logs packet metadata first, then flips one random bit with probability \texttt{corrupt}.
  \item \textbf{Duplication:} Immediately enqueues a second copy with probability \texttt{duplicate} (consuming link serialization).
  \item \textbf{Reordering hold:} Holds a packet with probability \texttt{reorder} until the next same-direction packet passes stages 1--4 or \nolinkurl{reorder_hold_max_ms} ($100\text{ ms}$) expires.
  \item \textbf{FIFO link queue:} Capacity $\text{queue\_cap} = 128$ packets per direction (tail drop \texttt{qfull} when full). Uses UDP-payload bytes $L$ (1034 B DATA, 10 B ACK): $\text{tx\_start} = \max(\text{arrival}, \text{last\_tx\_end})$, $\text{tx\_end} = \text{tx\_start} + L \cdot 8 / R$.
  \item \textbf{Propagation \& non-reordering jitter:} $\text{deliver\_at} = \max(\text{tx\_end} + d + U(-j,+j),\, \text{last\_deliver\_at})$.
\end{enumerate}

Pending deliveries use a min-heap ordered by \nolinkurl{deliver_at}; the event loop wakes \texttt{-{}-spin-us} prior to deadlines ($200\,\mu\text{s}$ Linux, $1\text{ ms}$ macOS with $2\text{ ms}$ sleep slicing) and busy-polls to remove OS timer slack. Randomness uses a counter-based \nolinkurl{splitmix64}$(\text{seed} \oplus (d \ll 56) \oplus i)$ generator drawing six fixed random values per arrival $i$ so timing shifts never alter impairment reproducibility.

\section{Event Log Format \& Scope Constraints}
All three binaries write \texttt{\#} metadata headers followed by synchronized \nolinkurl{CLOCK_MONOTONIC} ($\mu\text{s}$) CSV lines:
\begin{center}
\texttt{t\_us, prog, event, dir, type, seq, abs, plen, bytes, info}
\end{center}
\begin{table}[H]
\centering\small
\begin{tabularx}{\textwidth}{@{}lX@{}}
\toprule
Process & Key Recorded Events \\
\midrule
Sender (\texttt{S}) & \nolinkurl{START_SEND}, \nolinkurl{START_RETX}, \nolinkurl{START_ACK_RECV}, \texttt{SEND} (\texttt{tx}, \texttt{rto}), \texttt{RETX}, \texttt{TIMEOUT}, \nolinkurl{ACK_RECV}, \nolinkurl{ACK_IGNORED}, \nolinkurl{ACK_CORRUPT}, \texttt{RTT} (\texttt{r}, \texttt{srtt}, \texttt{rttvar}, \nolinkurl{rto_raw}, \texttt{rto}), \texttt{DONE}, \texttt{FAIL}. \\
Receiver (\texttt{R}) & \nolinkurl{START_RECV}, \nolinkurl{START_ACK_SEND}, \nolinkurl{CONFIG_MISMATCH}, \nolinkurl{RECV_NEW}, \nolinkurl{RECV_DUP}, \texttt{DISCARD}, \texttt{CORRUPT}, \texttt{MALFORMED}, \nolinkurl{ACK_SEND}, \texttt{DELIVER}, \texttt{DONE}, \nolinkurl{LINGER_END}, \texttt{FAIL}. \\
Emulator (\texttt{E}) & \texttt{PEER}, \texttt{IN} (\texttt{tidx}, \texttt{retx}), \texttt{DROP}, \texttt{CORRUPT}, \texttt{DUP}, \texttt{HOLD}, \texttt{RELEASE}, \nolinkurl{DELAY_RULE}, \texttt{SCHED} (\nolinkurl{tx_start}, \nolinkurl{tx_end}, \nolinkurl{deliver_at}), \texttt{OUT} (\nolinkurl{late_us}), \texttt{EXIT}. \\
\bottomrule
\end{tabularx}
\end{table}

\noindent\textbf{Known Constraints:} One unidirectional transfer per receiver process; single dynamically learned sender on emulator socket A; bounded 100 ms reorder hold; UDP-payload-only serialization accounting; no fast retransmit; POSIX/C11 Linux target (also compiles cleanly on macOS).

\end{document}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "report"))
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    html_path = os.path.join(args.out_dir, "protocol_spec.html")
    tex_path = os.path.join(args.out_dir, "protocol_spec.tex")

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(build_html())
    with open(tex_path, "w", encoding="utf-8") as f:
        f.write(build_tex())

    print(f"Wrote {html_path} and {tex_path}")


if __name__ == "__main__":
    main()
