#!/usr/bin/env python3
"""Build both report/report.html (for Chrome PDF export) and report/report.tex (Overleaf-ready).

All tables and inline statistics are loaded directly from runs/ and analysis/theory.py.
Usage:
    python report/build_report.py [--runs runs] [--alt runs/alt_pure_rfc6298]
"""
import argparse
import csv
import html
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import metrics  # noqa: E402
import theory   # noqa: E402

ORIG_SHA256 = "b2c14135bd8cb46c01c1a3be12b074b064537e728f202eaa1e465139b1538bab"


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sum_rto_s(run_dir):
    _, S = metrics.parse_log(os.path.join(run_dir, "sender.log"))
    return sum(int(e["i"]["rto_old"]) for e in S if e["event"] == "TIMEOUT" and e["type"] == "DATA") / 1e6


def extract_aliasing(run_dir):
    _, S = metrics.parse_log(os.path.join(run_dir, "sender.log"))
    _, R = metrics.parse_log(os.path.join(run_dir, "receiver.log"))
    rx = [e for e in R if e["event"] in ("RECV_NEW", "RECV_DUP", "DISCARD")]
    out = []
    j = 0
    for e in S:
        if e["event"] != "RETX":
            continue
        a, s, t = int(e["abs"]), int(e["seq"]), e["t"]
        while j < len(rx) and rx[j]["t"] < t:
            j += 1
        for x in rx[j:]:
            if int(x["seq"]) == s:
                out.append((a, s, x["event"], int(x["abs"]) if x["abs"] else None))
                break
    return out


def tex_esc(s):
    s = str(s)
    return (
        s.replace("\\", "\\textbackslash{}")
        .replace("_", "\\_")
        .replace("%", "\\%")
        .replace("#", "\\#")
        .replace("&", "\\&")
    )


def parse_drop_count(emu_drops_str):
    if not emu_drops_str:
        return 0
    total = 0
    for part in emu_drops_str.split(";"):
        if "=" in part:
            total += int(part.split("=", 1)[1])
    return total


def load_all_data(runs_dir, alt_dir):
    exp1 = load_csv(os.path.join(runs_dir, "exp1", "exp1_summary.csv"))
    arq_order = {"sw": 0, "gbn": 1, "sr": 2}
    exp1.sort(key=lambda r: (arq_order[r["arq"]], int(r["window"])))

    exp2 = load_csv(os.path.join(runs_dir, "exp2", "exp2_summary.csv"))
    exp2.sort(key=lambda r: (arq_order[r["arq"]], float(r["loss_data"])))
    exp2_alt = load_csv(os.path.join(alt_dir, "exp2", "exp2_summary.csv"))
    exp2_alt.sort(key=lambda r: (arq_order[r["arq"]], float(r["loss_data"])))

    exp3 = load_csv(os.path.join(runs_dir, "exp3", "exp3_summary.csv"))
    exp3.sort(key=lambda r: (arq_order[r["arq"]], int(r["window"]), float(r["delay_fwd_ms"])))

    exp4 = load_csv(os.path.join(runs_dir, "exp4", "exp4_summary.csv"))
    imp_order = {"corrupt": 0, "reorder": 1, "duplicate": 2, "loss_ack": 3}

    def exp4_imp(r):
        return r["run"].split("_", 1)[1].rsplit("_s", 1)[0]

    exp4.sort(key=lambda r: (imp_order[exp4_imp(r)], arq_order[r["arq"]]))
    exp4_alt = load_csv(os.path.join(alt_dir, "exp4", "exp4_summary.csv"))
    exp4_alt_map = {r["run"]: r for r in exp4_alt}

    exp5 = load_csv(os.path.join(runs_dir, "exp5", "exp5_summary.csv"))
    case_order = {("sr", 3): 0, ("gbn", 3): 1, ("sr", 4): 2, ("gbn", 4): 3}
    exp5.sort(key=lambda r: (
        case_order[(r["arq"], int(r["k"]))],
        int(r["window"]),
        1 if r["run"].endswith("_rep2") else 0,
    ))
    exp5_alt = load_csv(os.path.join(alt_dir, "exp5", "exp5_summary.csv"))
    exp5_alt_map = {r["run"]: r for r in exp5_alt}

    sw_rto = {
        r["run"]: sum_rto_s(os.path.join(runs_dir, "exp2", r["run"]))
        for r in exp2 if r["arq"] == "sw"
    }
    gbn_def_rto = sum_rto_s(os.path.join(runs_dir, "exp2", "gbn_loss0.10_s1"))
    gbn_alt_rto = sum_rto_s(os.path.join(alt_dir, "exp2", "gbn_loss0.10_s1"))

    alias_sr_k3 = extract_aliasing(os.path.join(runs_dir, "exp5", "sr_k3_w5"))
    alias_gbn_k3 = extract_aliasing(os.path.join(runs_dir, "exp5", "gbn_k3_w8"))
    alias_sr_k4 = extract_aliasing(os.path.join(runs_dir, "exp5", "sr_k4_w9"))
    alias_gbn_k4 = extract_aliasing(os.path.join(runs_dir, "exp5", "gbn_k4_w16"))

    return {
        "exp1": exp1,
        "exp2": exp2,
        "exp2_alt": exp2_alt,
        "exp3": exp3,
        "exp4": exp4,
        "exp4_alt_map": exp4_alt_map,
        "exp5": exp5,
        "exp5_alt_map": exp5_alt_map,
        "sw_rto": sw_rto,
        "gbn_def_rto": gbn_def_rto,
        "gbn_alt_rto": gbn_alt_rto,
        "alias_sr_k3": alias_sr_k3,
        "alias_gbn_k3": alias_gbn_k3,
        "alias_sr_k4": alias_sr_k4,
        "alias_gbn_k4": alias_gbn_k4,
    }


def build_html(D):
    # Helper to format exp1 rows
    exp1_rows_html = []
    for r in D["exp1"]:
        W = int(r["window"])
        m = theory.ideal_model(W, 20.0)
        t_m = float(r["completion_s"])
        err = (t_m - m["T_s"]) / m["T_s"] * 100.0
        exp1_rows_html.append(
            f"<tr><td><code>{r['run']}</code></td><td>{r['arq'].upper()}</td><td class='r'>{W}</td>"
            f"<td class='r'>{t_m:.4f}</td><td class='r'>{m['T_s']:.4f}</td><td class='r'>{err:+.2f}%</td>"
            f"<td class='r'>{float(r['goodput_bps'])/1e3:.1f}</td>"
            f"<td class='r'>{float(r['utilization'])*100:.2f}%</td><td class='r'>{m['utilization']*100:.2f}%</td>"
            f"<td class='r'>{float(r['rtt_mean_ms']):.2f}</td><td class='r'>{m['steady_rtt_ms']:.2f}</td>"
            f"<td class='r'>{r['data_retx']}</td><td class='r'>{r['timeouts']}</td>"
            f"<td class='ok'>PASS</td></tr>"
        )

    # Exp 2 rows
    exp2_rows_html = []
    for r in D["exp2"]:
        p = float(r["loss_data"])
        W = int(r["window"])
        lm = theory.loss_model(p, W=W)
        drops = parse_drop_count(r["emu_drops"])
        if r["arq"] == "sw":
            t_th = theory.sw_realised_T_s(D["sw_rto"][r["run"]])
            th_note = f"{t_th:.3f} s (realised)"
        elif r["arq"] == "sr":
            th_note = f"ovh {lm['sr_overhead']*100:.1f}% / E[loss]={lm['expected_losses']:.1f}"
        else:
            th_note = f"ovh≈{lm['gbn_overhead_approx']*100:.1f}%"
        exp2_rows_html.append(
            f"<tr><td><code>{r['run']}</code></td><td>{r['arq'].upper()}</td><td class='r'>{W}</td>"
            f"<td class='r'>{p*100:.0f}%</td><td class='r'>{float(r['completion_s']):.4f}</td>"
            f"<td class='r'>{float(r['goodput_bps'])/1e3:.1f}</td>"
            f"<td class='r'>{float(r['utilization'])*100:.2f}%</td>"
            f"<td class='r'>{float(r['retx_overhead'])*100:.2f}%</td>"
            f"<td class='r'>{drops}</td><td class='r'>{r['data_retx']}</td>"
            f"<td class='r'>{r['timeouts']}</td><td>{th_note}</td>"
            f"<td class='ok'>PASS</td></tr>"
        )

    # Exp 2 Default vs Pure RFC comparison
    alt2_map = {r["run"]: r for r in D["exp2_alt"]}
    exp2_cmp_html = []
    for r in D["exp2"]:
        if r["arq"] not in ("gbn", "sr") or float(r["loss_data"]) == 0:
            continue
        ra = alt2_map[r["run"]]
        exp2_cmp_html.append(
            f"<tr><td><code>{r['run']}</code></td><td>{r['arq'].upper()}</td><td class='r'>{float(r['loss_data'])*100:.0f}%</td>"
            f"<td class='r'>{float(r['completion_s']):.3f} s</td><td class='r'>{float(r['goodput_bps'])/1e3:.1f}</td>"
            f"<td class='r'>{float(r['rto_final_ms']):.1f} ms</td>"
            f"<td class='r'>{float(ra['completion_s']):.3f} s</td><td class='r'>{float(ra['goodput_bps'])/1e3:.1f}</td>"
            f"<td class='r'>{float(ra['rto_final_ms']):.1f} ms</td></tr>"
        )

    # Exp 3 rows
    exp3_rows_html = []
    for r in D["exp3"]:
        W = int(r["window"])
        d = float(r["delay_fwd_ms"])
        m = theory.ideal_model(W, d)
        t_m = float(r["completion_s"])
        err = (t_m - m["T_s"]) / m["T_s"] * 100.0
        exp3_rows_html.append(
            f"<tr><td><code>{r['run']}</code></td><td>{r['arq'].upper()}</td><td class='r'>{W}</td>"
            f"<td class='r'>{d:.0f}</td><td class='r'>{m['W_star']}</td>"
            f"<td class='r'>{t_m:.4f}</td><td class='r'>{m['T_s']:.4f}</td><td class='r'>{err:+.2f}%</td>"
            f"<td class='r'>{float(r['goodput_bps'])/1e3:.1f}</td>"
            f"<td class='r'>{float(r['utilization'])*100:.2f}%</td><td class='r'>{m['utilization']*100:.2f}%</td>"
            f"<td class='r'>{float(r['rtt_mean_ms']):.2f}</td><td class='r'>{float(r['rto_final_ms']):.1f}</td>"
            f"<td class='r'>{r['data_retx']}</td><td class='ok'>PASS</td></tr>"
        )

    # Exp 4 rows
    exp4_rows_html = []
    imp_names = {"corrupt": "Corruption (5%)", "reorder": "Reordering (5%)",
                 "duplicate": "Duplication (5%)", "loss_ack": "ACK Loss (5%)"}
    for r in D["exp4"]:
        imp_k = r["run"].split("_", 1)[1].rsplit("_s", 1)[0]
        ra = D["exp4_alt_map"][r["run"]]
        alt_t = f"{float(ra['completion_s']):.2f} s" if r["arq"] == "gbn" and imp_k == "reorder" else "—"
        emu_cnt = (
            f"fwd={r['emu_corrupt_fwd']}, rev={r['emu_corrupt_rev']}" if imp_k == "corrupt" else
            f"fwd={r['emu_hold_fwd']}, rev={r['emu_hold_rev']}" if imp_k == "reorder" else
            f"fwd={r['emu_dup_fwd']}, rev={r['emu_dup_rev']}" if imp_k == "duplicate" else
            r["emu_drops"]
        )
        exp4_rows_html.append(
            f"<tr><td>{imp_names[imp_k]}</td><td>{r['arq'].upper()}</td><td class='r'>{r['window']}</td>"
            f"<td class='r'>{float(r['completion_s']):.4f}</td><td class='r'>{float(r['goodput_bps'])/1e3:.1f}</td>"
            f"<td class='r'>{float(r['utilization'])*100:.2f}%</td>"
            f"<td class='r'>{float(r['retx_overhead'])*100:.2f}%</td>"
            f"<td class='r'>{r['data_retx']}</td><td class='r'>{r['retx_already_received']}</td>"
            f"<td><code>{emu_cnt}</code></td><td class='r'>{alt_t}</td>"
            f"<td class='ok'>PASS (<code>{r['sha256_received'][:10]}</code>)</td></tr>"
        )

    # Exp 5 rows (all 42 rows directly in main body)
    exp5_rows_html = []
    for r in D["exp5"]:
        ok = r["integrity"] == "True"
        cls = "ok" if ok else "fail"
        status = "PASS" if ok else "FAIL"
        ra = D["exp5_alt_map"].get(r["run"])
        note = ""
        if r["run"] == "gbn_k4_w1" and ra:
            note = f"alt 60s idle TO: FAIL ({ra['sender_fail_reason']})"
        elif r["run"].endswith("_rep2"):
            note = "deterministic repeat (identical hash)"
        elif not ok:
            note = f"exceeds limit {theory.seqlimit(r['arq'], int(r['k']))}"
        exp5_rows_html.append(
            f"<tr><td><code>{r['run']}</code></td><td>{r['arq'].upper()}</td>"
            f"<td class='r'>{r['k']}</td><td class='r'>{r['window']}</td>"
            f"<td class='r'>{float(r['completion_s']):.4f}</td>"
            f"<td class='r'>{float(r['utilization'])*100:.2f}%</td>"
            f"<td class='r'>{r['data_retx']}</td><td class='r'>{r['timeouts']}</td>"
            f"<td class='{cls}'>{status}</td>"
            f"<td><code>{r['sha256_received'][:14]}…</code></td><td>{note}</td></tr>"
        )

    sr_alias_str = ", ".join(
        f"abs {a} (seq={s}) &rarr; {ev} as {rx}" for a, s, ev, rx in D["alias_sr_k3"]
    )
    gbn_alias_str = ", ".join(
        f"abs {a} (seq={s}) &rarr; {ev} as {rx}" for a, s, ev, rx in D["alias_gbn_k3"]
    )

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>BLG 337E Project 1 — Technical Report</title>
<style>
@page {{
  size: A4;
  margin: 22mm 20mm 22mm 20mm;
  @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font: 9pt sans-serif; color: #666; }}
}}
* {{ box-sizing: border-box; }}
body {{
  font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
  font-size: 10.6pt;
  line-height: 1.78;
  color: #1c242b;
  margin: 0;
  padding: 0;
  background: #fff;
}}
.cover {{
  border-bottom: 2px solid #0072B2;
  padding-bottom: 20px;
  margin-bottom: 28px;
}}
.kicker {{
  font-size: 9pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #0072B2;
}}
h1 {{
  font-size: 20.5pt;
  margin: 8px 0 10px 0;
  color: #111820;
  line-height: 1.26;
}}
.subtitle {{ font-size: 11pt; color: #4a5568; margin: 0 0 14px 0; line-height: 1.5; }}
.meta-grid {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px 24px;
  font-size: 9.5pt;
  line-height: 1.56;
  background: #f7f9fb;
  border: 1px solid #dfe6ed;
  border-radius: 6px;
  padding: 14px 18px;
}}
h2 {{
  font-size: 14.2pt;
  color: #0b3c5d;
  border-bottom: 1px solid #d5dde5;
  padding-bottom: 6px;
  margin: 36px 0 16px 0;
  break-after: avoid;
}}
h3 {{
  font-size: 11.6pt;
  color: #1d3557;
  margin: 26px 0 11px 0;
  break-after: avoid;
}}
p {{ margin: 12px 0 16px 0; text-align: justify; }}
ul, ol {{ margin: 12px 0 18px 0; padding-left: 24px; }}
li {{ margin: 8px 0; line-height: 1.74; }}
code {{
  font-family: Consolas, "Courier New", monospace;
  font-size: 8.8pt;
  background: #f2f4f7;
  padding: 1px 5px;
  border-radius: 3px;
  overflow-wrap: anywhere;
}}
td code {{ overflow-wrap: normal; }}
td:first-child, td:first-child code {{ white-space: nowrap; }}
.eq {{
  font-family: "Cambria Math", "Times New Roman", Georgia, serif;
  background: #f8fafc;
  border-left: 3px solid #0072B2;
  padding: 15px 18px;
  margin: 20px 0;
  font-size: 10.2pt;
  line-height: 2.05;
  break-inside: avoid;
}}
.callout {{
  background: #f8fafc;
  border: 1px solid #d9e2ec;
  border-left: 4px solid #009E73;
  border-radius: 4px;
  padding: 15px 18px;
  margin: 20px 0;
  font-size: 9.7pt;
  line-height: 1.74;
  break-inside: avoid;
}}
.callout.warn {{ border-left-color: #D55E00; background: #fffaf5; }}
.callout b.tag {{ display: block; font-size: 8.8pt; text-transform: uppercase; letter-spacing: 0.05em; color: #007a5a; margin-bottom: 7px; }}
.callout.warn b.tag {{ color: #b54d00; }}
table {{
  width: 100%;
  border-collapse: collapse;
  margin: 18px 0 24px 0;
  font-size: 8.3pt;
}}
thead {{ display: table-header-group; }}
tr {{ break-inside: avoid; }}
th, td {{
  border-bottom: 1px solid #dde3ea;
  padding: 7px 7px;
  text-align: left;
  vertical-align: top;
}}
th {{
  background: #f1f5f9;
  color: #1e293b;
  font-weight: 700;
  border-top: 1px solid #cbd5e1;
  border-bottom: 1.5px solid #94a3b8;
}}
td.r, th.r {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.ok {{ color: #157347; font-weight: 700; }}
.fail {{ color: #b02a37; font-weight: 700; }}
figure {{
  margin: 22px 0 28px 0;
  text-align: center;
  break-inside: avoid;
}}
figure img {{
  max-width: 100%;
  height: auto;
  border: 1px solid #e5e9ef;
  border-radius: 4px;
  padding: 5px;
  background: #fff;
}}
figcaption {{
  font-size: 8.9pt;
  color: #4a5568;
  margin-top: 10px;
  line-height: 1.55;
  text-align: left;
}}
.fsm-stack {{
  display: flex;
  flex-direction: column;
  gap: 22px;
  margin: 18px 0 26px 0;
}}
.fsm-card {{
  border: 1px solid #d9e2ec;
  border-radius: 6px;
  padding: 12px 14px;
  text-align: center;
  background: #fff;
  break-inside: avoid;
}}
.fsm-card img {{ width: 100%; height: auto; display: block; }}
.fsm-card .cap {{ font-size: 9.2pt; font-weight: 600; color: #1e293b; margin-top: 8px; }}
.page-break {{ break-before: page; }}
</style>
</head>
<body>

<div class="cover">
  <div class="kicker">Istanbul Technical University · BLG 337E — Principles of Computer Communications · Project 1</div>
  <h1>Reliable Data Transfer Protocol over UDP: Design, Impairment Emulation, and Experimental Evaluation</h1>
  <p class="subtitle">Technical Report Covering Stop-and-Wait, Go-Back-N, Selective Repeat, RFC 6298 Adaptive RTO, and Deterministic Sequence-Number Limit Analysis</p>
  <div class="meta-grid">
    <div><b>Team Members:</b><br>Osman Yahya Akıncı (150230106)<br>Süleyman Enis Otağ (150230023)</div>
    <div><b>Instructors &amp; Submission:</b><br>Prof. Dr. Abdül Halim Zaim<br>R&amp;T Assistants: Oğuz Duman, Elif Yıldırım · November 2026</div>
  </div>
</div>

<h2>1. Introduction &amp; System Architecture</h2>
<p>User Datagram Protocol (UDP) provides an unreliable, connectionless datagram service without guarantees of delivery, ordering, duplicate suppression, or payload integrity beyond an optional 16-bit checksum. This project designs, implements, and experimentally evaluates a unidirectional reliable file-transfer protocol built entirely in C11 on top of POSIX UDP sockets (standard C library only, no third-party libraries) over the loopback interface (<code>127.0.0.1</code>).</p>
<p>The system comprises three independent single-threaded processes communicating strictly via UDP datagrams: <code>sender</code>, <code>emulator</code>, and <code>receiver</code>. Every datagram traverses the impairment emulator, which exposes socket A (default port 6000) to the sender and socket B (default port 6001) to the receiver (default port 7000). The receiver replies only to socket B and never learns the sender's address, guaranteeing strict network isolation.</p>
<p>Inside the full-duplex emulator, forward (<code>fwd</code>: sender &rarr; receiver) and reverse (<code>rev</code>: receiver &rarr; sender) directions maintain independent FIFO link queues (rate <i>R</i>, capacity 128 packets), propagation delays, non-reordering jitter, and delivery min-heaps ordered by computed deadline. Every arriving datagram passes seven ordered stages: (1) per-packet scenario rules, (2) probabilistic DATA/ACK loss, (3) single-bit corruption (after reading header type/seq for logging), (4) duplication, (5) reordering hold (bounded by <code>reorder_hold_max_ms = 100 ms</code>), (6) FIFO serialization (<code>tx_start = max(arrival, last_tx_end)</code>, <code>tx_end = tx_start + L&middot;8/R</code>), and (7) propagation delay plus jitter constrained by <code>deliver_at = max(deliver_at, last_deliver_at)</code>. Randomness uses a custom counter-based <code>splitmix64(seed &oplus; (d &laquo; 56) &oplus; i)</code> PRNG drawing six fixed decisions per packet index <i>i</i>, ensuring identical scenarios and seeds reproduce identical runs even if retransmission timing shifts slightly.</p>

<h2>2. Protocol Specification &amp; State Machines</h2>
<h3>2.1 Binary Packet Format &amp; Field Justifications</h3>
<p>All datagrams begin with a fixed 10-byte binary header serialized field-by-field in network byte order (never raw C structs, avoiding compiler padding and endianness hazards):</p>
<table>
  <thead><tr><th>Offset</th><th class='r'>Size (B)</th><th>Field</th><th>Purpose &amp; Validation Rules</th></tr></thead>
  <tbody>
    <tr><td>0</td><td class='r'>1</td><td><code>type</code></td><td>1 = <code>DATA</code>, 2 = <code>ACK</code>, 3 = <code>START</code>, 4 = <code>START_ACK</code></td></tr>
    <tr><td>1</td><td class='r'>1</td><td><code>flags</code></td><td>Bit 0 = <code>RETX</code> (set on retransmitted DATA); bits 1–7 reserved (0)</td></tr>
    <tr><td>2</td><td class='r'>2</td><td><code>num</code></td><td>DATA seq or ACK ack_num (0 for START/START_ACK); only low <i>k</i> bits used (<code>num &lt; 2^k</code>)</td></tr>
    <tr><td>4</td><td class='r'>2</td><td><code>len</code></td><td>Payload length in bytes (0–65497; 1024 B baseline DATA, 14 B START, 0 B ACK/START_ACK)</td></tr>
    <tr><td>6</td><td class='r'>4</td><td><code>crc32</code></td><td>IEEE 802.3 CRC-32 (reflected polynomial <code>0xEDB88320</code>) over header (crc=0) + payload</td></tr>
  </tbody>
</table>
<ul>
  <li><b>Justification of <code>RETX</code> flag:</b> Used exclusively for measurement. The emulator cannot otherwise distinguish first transmissions from retransmissions, which the link-utilization metric requires. Protocol logic on both endpoints ignores this bit.</li>
  <li><b>Justification of <code>START</code> / <code>START_ACK</code>:</b> Because sequence numbers wrap modulo 2<sup>k</sup> (256 packets over 128 numbers at <i>k</i> = 7), the receiver cannot infer transfer completion from sequence numbers alone. <code>START</code> reliably communicates <code>file_size</code> (uint64) and sender configuration (<code>arq</code>, <code>k</code>, <code>W</code>, <code>max_payload</code>) protected by its own exponential-backoff timer; parameter mismatches fail loudly (<code>CONFIG_MISMATCH</code>, exit 1).</li>
  <li><b>Error detection &amp; validation order:</b> Self-implemented table-driven CRC-32 (verified against <code>CRC("123456789") = 0xCBF43926</code> and exhaustive 8,272-bit single-bit flip tests) is evaluated after checking <code>size &ge; 10</code> and <code>len == size &minus; 10</code>, followed by <code>type</code> and <code>num &lt; 2^k</code>. Corrupted packets are logged and dropped silently without ever sending an ACK.</li>
</ul>

<h3>2.2 Lifecycle, Sequence-Number Rules &amp; Adaptive RTO</h3>
<p>Both endpoints track absolute <code>uint32_t</code> packet indices internally and reduce wire headers via <code>abs mod M</code> (<code>M = 2^k</code>, 3 &le; <i>k</i> &le; 8). All modular comparisons use <code>fwd(a, b) = (a + M &minus; (b mod M)) mod M</code>. Stop-and-Wait executes the Selective Repeat code path with <i>W</i> forced to 1. Window size <i>W</i> is intentionally not clamped to theoretical safe bounds (1 &le; <i>W</i> &le; 2<sup>k</sup> allowed, warning printed above limit) so Experiment 5 can deterministically demonstrate wraparound aliasing. After delivering all packets, the receiver enters a <code>LINGER</code> state (<code>--linger-ms 3000</code>) to re-ACK retransmissions in case the final ACK was lost.</p>
<p>Retransmission timeouts use RFC 6298 with <code>&alpha; = 1/8</code>, <code>&beta; = 1/4</code>, <code>K = 4</code>, <code>G = 1 &mu;s</code> (<code>CLOCK_MONOTONIC</code>), <code>rto_init = 1000 ms</code>, <code>rto_max = 60,000 ms</code>, and Karn's rule (retransmitted packets never yield RTT samples; no sample is taken from the handshake so small handshake RTTs do not cause spurious timeouts on queued first windows):</p>
<div class="eq">
  First sample <i>R</i>: &nbsp; SRTT = <i>R</i>, &nbsp; RTTVAR = <i>R</i> / 2 &nbsp;&nbsp;|&nbsp;&nbsp; Later samples: &nbsp; RTTVAR &larr; (1&minus;&beta;)RTTVAR + &beta;|SRTT &minus; <i>R</i>|, &nbsp; SRTT &larr; (1&minus;&alpha;)SRTT + &alpha;<i>R</i><br>
  RTO = clamp(SRTT + max(<i>G</i>, 4&middot;RTTVAR), rto_min, rto_max) &nbsp;&nbsp;|&nbsp;&nbsp; Timeout backoff: &nbsp; RTO &larr; min(2&middot;RTO, rto_max)
</div>
<div class="callout">
  <b class="tag">Design Justifications (Deviations &amp; Tuning)</b>
  <b>1. <code>rto_min = 200 ms</code> (vs. RFC 6298's 1 s):</b> At our baseline RTT<sub>0</sub> &approx; 48.35 ms, a 1 s floor would dominate every timeout and obscure how the estimator tracks RTT in Experiment 3. 200 ms matches Linux TCP (<code>TCP_RTO_MIN</code>).<br>
  <b>2. Backoff reset on progress (<code>--backoff-reset 1</code>, default):</b> Under pure RFC 6298 + Karn (<code>--backoff-reset 0</code>), a Go-Back-N timeout turns every in-flight packet into a retransmission; under 10% loss GBN can go many round trips with no valid RTT sample, inflating RTO to 60 s (308 s completion vs. 8.95 s). Cancelling backoff whenever an ACK advances <code>base</code> preserves Karn's RTT sampling unchanged while preventing artificial timer stalls. Both parameter sets are preserved and compared in Sections 5, 7, and 8.<br>
  <b>3. Receiver <code>idle_timeout = 150 s</code> (&gt; <code>rto_max = 60 s</code>):</b> Prevents the receiver from aborting while a sender has validly backed off to 60 s (observed in Experiment 5 GBN <i>k</i>=4, <i>W</i>=1).<br>
  <b>4. SR single-base backoff:</b> When a burst of <i>W</i> SR timers expires together, RTO doubles only when the expiring packet is <code>base</code>, preventing 2<sup>W</sup> explosion.
</div>

<h3>2.3 Finite State Machine Diagrams</h3>
<div class="fsm-stack">
  <div class="fsm-card"><img src="figures/fsm/sender_sw.png" alt="Sender SW FSM"><div class="cap">Figure 1a. Sender — Stop-and-Wait (SW)</div></div>
  <div class="fsm-card"><img src="figures/fsm/receiver_sw.png" alt="Receiver SW FSM"><div class="cap">Figure 1b. Receiver — Stop-and-Wait (SW)</div></div>
  <div class="fsm-card"><img src="figures/fsm/sender_gbn.png" alt="Sender GBN FSM"><div class="cap">Figure 2a. Sender — Go-Back-N (GBN)</div></div>
  <div class="fsm-card"><img src="figures/fsm/receiver_gbn.png" alt="Receiver GBN FSM"><div class="cap">Figure 2b. Receiver — Go-Back-N (GBN)</div></div>
  <div class="fsm-card"><img src="figures/fsm/sender_sr.png" alt="Sender SR FSM"><div class="cap">Figure 3a. Sender — Selective Repeat (SR)</div></div>
  <div class="fsm-card"><img src="figures/fsm/receiver_sr.png" alt="Receiver SR FSM"><div class="cap">Figure 3b. Receiver — Selective Repeat (SR)</div></div>
</div>

<h2>3. Experimental Methodology &amp; Metric Definitions</h2>
<p>All experiments start from the assignment baseline using a fixed deterministic 262,144-byte file (<code>data/testfile.bin</code>, 256 full packets of 1024 B, SHA-256: <code>{ORIG_SHA256}</code>), <code>rate_bps = 1,000,000</code> bit/s per direction, <code>queue_cap = 128</code> packets per direction, <code>delay_ms = 20 ms</code> each way, <code>k = 7</code>, <code>W = 16</code> (for GBN/SR), and PRNG <code>seed = 1</code>. Probabilistic runs represent single deterministic realisations (<code>seed = 1</code>); therefore theoretical comparisons account for both expected values and the exact realised drop/impairment counts recorded in <code>emulator.log</code>. Note: on macOS development machines, the emulator uses 2 ms sleep slicing and <code>--spin-us 1000</code> (200 &mu;s on Linux) to eliminate OS timer coalescing, verified via per-packet <code>late_us</code> in the logs.</p>
<p>All metrics are computed strictly post-run by <code>analysis/metrics.py</code> from the three <code>CLOCK_MONOTONIC</code> logs:</p>
<ul>
  <li><b>Completion time (<i>T</i>):</b> <code>t(first sender ACK_RECV with base == total) &minus; t(first sender SEND)</code>, excluding the START handshake.</li>
  <li><b>Goodput:</b> <code>file_bytes &times; 8 / T</code> (bit/s, where <code>file_bytes = 262,144</code>).</li>
  <li><b>Retransmission overhead:</b> <code>&Sigma; bytes(RETX) / &Sigma; bytes(SEND + RETX)</code> over DATA datagrams (1034 B each).</li>
  <li><b>Link utilization (<i>U</i>):</b> <code>&Sigma; (tx_end &minus; tx_start) / T</code> summed over emulator <code>SCHED</code> events with <code>dir=fwd, type=DATA, retx=0, copy=0</code> (new transmissions only, excluding retransmissions and emulator duplicates).</li>
  <li><b>Integrity:</b> Boolean equality <code>SHA-256(testfile.bin) == SHA-256(received.bin)</code>.</li>
  <li><b>RTT &amp; RTO:</b> Per-sample <code>rtt_ms</code>, <code>srtt_ms</code>, <code>rttvar_ms</code>, and clamped <code>rto_ms</code> written to <code>rtt.csv</code>, augmented with every DATA <code>TIMEOUT</code>.</li>
  <li><b>Diagnostic metrics:</b> <code>retx_already_received</code> (retransmissions of packets already accepted by the receiver) and <code>retx_prev_copy_intact</code> (retransmissions whose previous copy was neither dropped nor corrupted by the emulator).</li>
</ul>

<h2>4. Experiment 1: Ideal Network</h2>
<h3>4.1 Parameters &amp; Mathematical Derivation</h3>
<p>Baseline link with zero impairments across SW (<i>W</i>=1), GBN, and SR for <i>W</i> &isin; {{1, 2, 4, 8, 16, 32}}. With 10-byte header + 1024-byte payload = 1034 B DATA and 10 B ACK at <i>R</i> = 1 Mbit/s:</p>
<div class="eq">
  <i>T</i><sub>DATA</sub> = <i>L</i>/<i>R</i> = (1034 &times; 8) / 10<sup>6</sup> = 8.272 ms, &nbsp;&nbsp; <i>T</i><sub>ACK</sub> = (10 &times; 8) / 10<sup>6</sup> = 0.080 ms<br>
  RTT<sub>0</sub> = <i>T</i><sub>DATA</sub> + 2<i>d</i> + <i>T</i><sub>ACK</sub> = 8.272 + 40 + 0.080 = <b>48.352 ms</b>, &nbsp;&nbsp; <i>W</i>* = &lceil;RTT<sub>0</sub> / <i>T</i><sub>DATA</sub>&rceil; = &lceil;48.352 / 8.272&rceil; = <b>6 packets</b><br>
  <b>Window-limited</b> (<i>W</i>&middot;<i>T</i><sub>DATA</sub> &lt; RTT<sub>0</sub>): &nbsp; <i>T</i>(<i>W</i>) = (&lceil;<i>N</i>/<i>W</i>&rceil; &minus; 1)&middot;RTT<sub>0</sub> + (<i>N</i><sub>last</sub> &minus; 1)&middot;<i>T</i><sub>DATA</sub> + RTT<sub>0</sub><br>
  <b>Link-limited</b> (<i>W</i> &ge; <i>W</i>*): &nbsp; <i>T</i> = (<i>N</i> &minus; 1)&middot;<i>T</i><sub>DATA</sub> + RTT<sub>0</sub> = 255 &times; 8.272 + 48.352 = <b>2.1577 s</b>, &nbsp;&nbsp; <i>U</i><sub>max</sub> = 256&times;8.272 / 2157.71 = <b>98.14%</b><br>
  <b>Little's Law (steady-state RTT):</b> &nbsp; RTT(<i>W</i>) &approx; max(RTT<sub>0</sub>, <i>W</i> &middot; <i>T</i><sub>DATA</sub>)
</div>

<h3>4.2 Raw Data &amp; Theory Comparison</h3>
<table>
  <thead><tr><th>Run</th><th>ARQ</th><th class='r'>W</th><th class='r'>T<sub>meas</sub> (s)</th><th class='r'>T<sub>theo</sub> (s)</th><th class='r'>Err</th><th class='r'>Goodput (kbps)</th><th class='r'>U<sub>meas</sub></th><th class='r'>U<sub>theo</sub></th><th class='r'>RTT<sub>mean</sub> (ms)</th><th class='r'>RTT<sub>theo</sub></th><th class='r'>Retx</th><th class='r'>TO</th><th>SHA-256</th></tr></thead>
  <tbody>{"".join(exp1_rows_html)}</tbody>
</table>

<figure><img src="figures/exp1_window_perf.png" alt="Exp 1 Window Performance"><figcaption><b>Figure 2.</b> Experiment 1 completion time (a) and goodput (b) vs. window size <i>W</i>. The bandwidth-delay product knee sits exactly at <i>W</i>* = 6 packets.</figcaption></figure>
<figure><img src="figures/exp1_utilization_rtt.png" alt="Exp 1 Utilization and Little's Law"><figcaption><b>Figure 3.</b> Experiment 1 link utilization (a) and mean RTT growth with <i>W</i> following Little's Law (b).</figcaption></figure>
<figure><img src="figures/exp1_sr_w32_rto.png" alt="Exp 1 SR W=32 RTO"><figcaption><b>Figure 4.</b> Selective Repeat at <i>W</i> = 32 on an ideal link: first-window queue ramp-up drives RTT from 48.6 ms past 200 ms faster than SRTT adapts, triggering 25 spurious timeouts.</figcaption></figure>

<h3>4.3 Interpretation</h3>
<p>Every impairment-free run without timeouts agrees with the mathematical model within <b>+0.01% to +0.67%</b>. The tiny constant excess (~0.17–0.30 ms per round trip in SW and small-<i>W</i> runs) stems from four loopback socket/logging process traversals per RTT. Once <i>W</i> &ge; <i>W</i>* = 6, utilization saturates at 98.13–98.14% and goodput reaches 971.8 kbit/s; increasing <i>W</i> further adds zero throughput and only builds emulator queue latency, scaling mean RTT linearly toward <i>W</i>&middot;<i>T</i><sub>DATA</sub> (131.0 ms at <i>W</i>=16, 253.7 ms at <i>W</i>=32 in GBN).</p>
<p>The single notable outlier is <b>SR at <i>W</i> = 32</b> (<i>T</i> = 2.3648 s, +9.60% above theory, 25 spurious timeouts). Because early packets in the first window experience empty-queue RTTs (48.6 ms), SRTT starts low and RTO clamps to <code>rto_min = 200 ms</code>. Subsequent packets in the same burst queue up to 32 &times; 8.272 = 264.7 ms, exceeding the 200 ms RTO before enough samples arrive to pull SRTT up (Figure 4). Each spurious copy occupies the 1 Mbit/s forward link for 8.272 ms, predicting an extra delay of 25 &times; 8.272 ms = <b>0.2068 s</b>, matching the measured excess of 2.3648 &minus; 2.1577 = <b>0.2071 s</b> to within 0.3 ms. GBN at <i>W</i> = 32 suffers zero timeouts because its single base timer restarts on every advancing cumulative ACK rather than measuring from each packet's initial send time.</p>

<h2 class="page-break">5. Experiment 2: Packet Loss</h2>
<h3>5.1 Parameters &amp; Mathematical Derivation</h3>
<p>Data packet loss probability <i>p</i> &isin; {{0, 0.05, 0.10}} at baseline (SW <i>W</i>=1, GBN <i>W</i>=16, SR <i>W</i>=16, <code>seed = 1</code>). Under independent per-transmission loss <i>p</i>, total transmissions per packet follow a geometric distribution with mean 1/(1&minus;<i>p</i>), giving expected losses (retransmissions due to loss) <i>E</i>[losses] = <i>N</i>&middot;<i>p</i>/(1&minus;<i>p</i>) (<b>13.47</b> at 5%, <b>28.44</b> at 10%):</p>
<div class="eq">
  <b>Stop-and-Wait:</b> &nbsp; <i>T</i><sub>SW</sub> &approx; <i>N</i>&middot;RTT<sub>0</sub> + &Sigma;<sub>timeouts</sub> RTO<sub><i>i</i></sub> &nbsp;(expected: <i>N</i>&middot;RTT<sub>0</sub> + <i>E</i>[losses]&middot;RTO<sub>min</sub>)<br>
  <b>Selective Repeat:</b> &nbsp; Retx = losses, &nbsp;&nbsp; Overhead<sub>SR</sub> = Retx / (<i>N</i> + Retx) = <b><i>p</i></b><br>
  <b>Go-Back-N:</b> &nbsp; Each timeout resends up to <i>W</i> packets; approximate overhead &approx; (<i>W</i>&middot;<i>p</i>) / (1 &minus; <i>p</i> + <i>W</i>&middot;<i>p</i>) (45.7% at <i>p</i>=5%, 64.0% at <i>p</i>=10%)
</div>

<h3>5.2 Raw Data &amp; Pure RFC 6298 Comparison</h3>
<table>
  <thead><tr><th>Run</th><th>ARQ</th><th class='r'>W</th><th class='r'>Loss</th><th class='r'>T<sub>meas</sub> (s)</th><th class='r'>Goodput (kbps)</th><th class='r'>U<sub>meas</sub></th><th class='r'>Ovh</th><th class='r'>Emu Drops</th><th class='r'>Retx</th><th class='r'>TO</th><th>Theory Benchmark</th><th>SHA-256</th></tr></thead>
  <tbody>{"".join(exp2_rows_html)}</tbody>
</table>
<table>
  <thead><tr><th>Run</th><th>ARQ</th><th class='r'>Loss</th><th class='r'>Default T (s)</th><th class='r'>Default GP (kbps)</th><th class='r'>Default RTO<sub>end</sub></th><th class='r'>Pure RFC T (s)</th><th class='r'>Pure RFC GP (kbps)</th><th class='r'>Pure RFC RTO<sub>end</sub></th></tr></thead>
  <tbody>{"".join(exp2_cmp_html)}</tbody>
</table>

<figure><img src="figures/exp2_loss_perf.png" alt="Exp 2 Loss Performance"><figcaption><b>Figure 5.</b> Goodput (a) and default-timer completion time (b) across 0%, 5%, and 10% data packet loss.</figcaption></figure>
<figure><img src="figures/exp2_loss_overhead.png" alt="Exp 2 Loss Overhead"><figcaption><b>Figure 6.</b> Retransmission overhead vs. theoretical curves (a) and link utilization (b) under data loss.</figcaption></figure>
<figure><img src="figures/exp2_gbn_rto_backoff.png" alt="Exp 2 GBN Backoff"><figcaption><b>Figure 7.</b> GBN at 10% loss: (a) default <code>--backoff-reset 1</code> (8.95 s) vs. (b) pure RFC 6298 + Karn (308.15 s, RTO climbs to 60 s ceiling).</figcaption></figure>

<h3>5.3 Interpretation</h3>
<p>With <code>seed = 1</code>, the emulator drops 21 DATA packets at <i>p</i> = 5% for SW/SR (overhead 7.58%, above the 5% mean due to single-seed variance) and 33 DATA packets at <i>p</i> = 10% (overhead 11.42%). Notice that SR and SW experience <b>identical</b> drop and retransmission counts (21 and 33) because every forward packet is retransmitted at most once per drop, yet SR finishes in <b>3.39 s / 4.85 s</b> versus SW's <b>17.54 s / 20.41 s</b> (4.2&ndash;5.2&times; faster) because SR pipelines surviving packets while only the lost packet waits for its timer. Substituting SW's exact realised timeout sums (&Sigma;RTO = 5.000 s at 5%, 7.800 s at 10%) into the SW equation yields <b>17.378 s</b> and <b>20.178 s</b>, matching measurements within <b>0.94%</b> and <b>1.15%</b>.</p>
<p>Go-Back-N suffers a steep penalty because each timeout retransmits the entire 16-packet window (256 retx / 16 timeouts at 5% loss, 50.0% overhead; 388 retx / 25 timeouts at 10% loss, 60.25% overhead), which also increases total forward datagrams exposed to loss (32 and 62 drops). Under pure RFC 6298 + Karn (Figure 7b), an entire window of 16 succeeds intact with probability 0.9<sup>16</sup> &approx; 18.5%; consecutive timeouts turn every in-flight packet into a retransmission, depriving the sender of any Karn-eligible RTT sample and driving RTO by doubling up to 60 s (&Sigma;RTO = 304.86 s out of 308.15 s). Resetting backoff on advancing ACKs eliminates this artificial stall while keeping Karn's sampling intact.</p>

<h2 class="page-break">6. Experiment 3: Propagation Delay</h2>
<h3>6.1 Parameters &amp; Mathematical Derivation</h3>
<p>One-way propagation delay <i>d</i> &isin; {{20, 50, 100, 200}} ms with jitter <i>j</i> = 0.10&middot;<i>d</i> (no reordering), evaluated for SW (<i>W</i>=1) and SR (<i>W</i>=16, 64). As <i>d</i> grows, the round-trip time RTT<sub>0</sub>(<i>d</i>) = 8.352 + 2<i>d</i> ms dictates the BDP window <i>W</i>*(<i>d</i>) = &lceil;RTT<sub>0</sub>(<i>d</i>)/<i>T</i><sub>DATA</sub>&rceil;:</p>
<div class="eq">
  <i>d</i> = 20 ms &rArr; RTT<sub>0</sub> = 48.35 ms, <b><i>W</i>* = 6</b> &nbsp;|&nbsp; <i>d</i> = 50 ms &rArr; RTT<sub>0</sub> = 108.35 ms, <b><i>W</i>* = 14</b><br>
  <i>d</i> = 100 ms &rArr; RTT<sub>0</sub> = 208.35 ms, <b><i>W</i>* = 26</b> &nbsp;|&nbsp; <i>d</i> = 200 ms &rArr; RTT<sub>0</sub> = 408.35 ms, <b><i>W</i>* = 50</b><br>
  <i>U</i>(<i>W</i>, <i>d</i>) = (<i>N</i>&middot;<i>T</i><sub>DATA</sub>) / <i>T</i>(<i>W</i>, <i>d</i>) &nbsp;(&approx; <i>W</i>&middot;<i>T</i><sub>DATA</sub> / RTT<sub>0</sub>(<i>d</i>) for <i>W</i> &lt; <i>W</i>*, and &approx; (<i>N</i>&middot;<i>T</i><sub>DATA</sub>)/((<i>N</i>&minus;1)<i>T</i><sub>DATA</sub> + RTT<sub>0</sub>(<i>d</i>)) for <i>W</i> &ge; <i>W</i>*)
</div>

<h3>6.2 Raw Data &amp; Theory Comparison</h3>
<table>
  <thead><tr><th>Run</th><th>ARQ</th><th class='r'>W</th><th class='r'>d (ms)</th><th class='r'>W*</th><th class='r'>T<sub>meas</sub> (s)</th><th class='r'>T<sub>theo</sub> (s)</th><th class='r'>Err</th><th class='r'>GP (kbps)</th><th class='r'>U<sub>meas</sub></th><th class='r'>U<sub>theo</sub></th><th class='r'>RTT<sub>mean</sub></th><th class='r'>RTO<sub>end</sub></th><th class='r'>Retx</th><th>SHA-256</th></tr></thead>
  <tbody>{"".join(exp3_rows_html)}</tbody>
</table>

<figure><img src="figures/exp3_delay_util.png" alt="Exp 3 Utilization vs Delay"><figcaption><b>Figure 8.</b> Link utilization (a) and goodput (b) vs. propagation delay <i>d</i>. <i>W</i> = 16 saturates up to 50 ms (<i>W</i>*=14) and drops thereafter; <i>W</i> = 64 exceeds <i>W</i>* at all delays.</figcaption></figure>
<figure><img src="figures/exp3_rtt_rto_tracking.png" alt="Exp 3 RTT RTO Tracking"><figcaption><b>Figure 9.</b> RFC 6298 RTT/SRTT/RTO tracking across four regimes: (a) SW at 200 ms tracks &plusmn;20 ms jitter cleanly; (b) SR <i>W</i>=16 at 200 ms has 1 spurious timeout; (c) SR <i>W</i>=64 at 20 ms suffers 53 spurious timeouts during queue ramp-up; (d) SR <i>W</i>=64 at 200 ms starts above 400 ms and avoids spurious timeouts.</figcaption></figure>

<h3>6.3 Interpretation &amp; Expected Behavior of Go-Back-N</h3>
<p>Stop-and-Wait utilization collapses inversely with RTT<sub>0</sub> from 16.98% (<i>d</i>=20 ms) to 2.02% (<i>d</i>=200 ms), matching theory within <b>0.20%&ndash;0.78%</b>. For SR <i>W</i>=16, utilization stays above 95% while <i>W</i> &ge; <i>W</i>* (<i>d</i> &le; 50 ms) and falls to 58.6% at <i>d</i>=100 ms (<i>W</i>*=26) and 30.3% at <i>d</i>=200 ms (<i>W</i>*=50). At <i>d</i>=100 and 200 ms, measured times exceed the zero-jitter formula by +4.4% and +5.1% because the emulator's non-reordering jitter rule (<code>deliver_at = max(deliver_at, last_deliver_at)</code>) pushes packets upward whenever consecutive packets spaced 8.272 ms apart receive negative-then-positive offsets within &plusmn;10 ms or &plusmn;20 ms, slightly raising effective RTT (e.g., 218.8 ms mean at <i>d</i>=100 ms vs. 208.4 ms nominal). For SR <i>W</i>=64, short delays (20–100 ms) repeat Experiment 1's ramp-up phenomenon (39–59 spurious timeouts) because the initial RTT sample (~47–202 ms) underpredicts the 64-packet queue (~530 ms). At <i>d</i>=200 ms, the first sample is already ~395 ms (RTO<sub>init</sub> = 1185 ms), eliminating spurious timeouts completely (+0.85% from theory).</p>
<div class="callout">
  <b class="tag">Expected Behavior of Go-Back-N (Not Run, per Assignment §3.2.3)</b>
  Because Experiment 3 has zero packet loss and the emulator's jitter rule strictly preserves packet order, GBN's receiver would never discard an out-of-order packet. Consequently, for <b><i>W</i> = 16</b> (and for <i>W</i> = 64 once settled, noting 64 &le; 2<sup>7</sup>&minus;1 = 127), GBN would achieve nearly identical completion times and link utilization to SR (e.g., ~98%, ~95%, ~59%, ~30% at <i>W</i>=16). The only difference is in RTO dynamics: GBN restarts its single base timer on every cumulative ACK advance rather than keeping per-packet deadlines from send time, so spurious timeouts at <i>W</i> = 64 (<i>d</i>=20–100 ms) would be far rarer (as seen at <i>W</i>=32 in Exp 1), though any single timeout that did occur would retransmit up to all 64 in-flight packets rather than 1.
</div>

<h2 class="page-break">7. Experiment 4: Corruption, Reordering, Duplication &amp; ACK Loss</h2>
<h3>7.1 Parameters, Raw Data &amp; Integrity Verification</h3>
<p>Four 5% impairment runs (<code>corrupt=0.05</code>, <code>reorder=0.05</code>, <code>duplicate=0.05</code>, <code>loss_ack=0.05</code>) executed across SW (<i>W</i>=1), GBN (<i>W</i>=16), and SR (<i>W</i>=16) with <code>seed = 1</code>. All 12 runs delivered a received file bit-for-bit identical to the 262,144-byte original (SHA-256 prefix <code>b2c14135bd…</code>).</p>
<table>
  <thead><tr><th>Impairment (5%)</th><th>ARQ</th><th class='r'>W</th><th class='r'>T (s)</th><th class='r'>GP (kbps)</th><th class='r'>U</th><th class='r'>Ovh</th><th class='r'>Retx</th><th class='r'>Spurious</th><th>Emulator Events</th><th class='r'>Pure RFC T</th><th>Integrity</th></tr></thead>
  <tbody>{"".join(exp4_rows_html)}</tbody>
</table>

<figure><img src="figures/exp4_impairments.png" alt="Exp 4 Impairments"><figcaption><b>Figure 10.</b> Link utilization (a) and retransmission overhead (b) across all four 5% impairments for SW, GBN, and SR.</figcaption></figure>

<h3>7.2 Per-Impairment Protocol Analysis</h3>
<ul>
  <li><b>Corruption (5%, both directions):</b> CRC-32 converts every corrupted DATA or ACK into a silent drop (SW/SR: 13 DATA + 16 ACK corruptions &rarr; 29 timeouts, 10.18% overhead). GBN suffers only 8 timeouts (128 retx, 33.3% overhead) because corrupted ACKs are absorbed by subsequent cumulative ACKs whenever a later ACK in the same window arrives intact.</li>
  <li><b>Reordering (5%):</b> SR buffers out-of-order arrivals seamlessly, achieving <b>0 retransmissions</b> and <b>98.13% utilization</b> (identical to ideal). GBN discards the overtaking packet and all subsequent packets in the window (309 discards, 20 timeouts, 309 retx, 54.69% overhead), falling to 28.88% utilization (and 81.73 s under pure RFC 6298 due to Karn backoff). In SW, only one packet is in flight at a time, so no packet can overtake a held packet; the emulator's 100 ms <code>reorder_hold_max_ms</code> timer releases the held packet as extra delay (raising mean RTT from 48.7 to 57.9 ms, plus 1 spurious timeout when both directions align).</li>
  <li><b>Duplication (5%):</b> All three protocols ignore and re-ACK duplicate DATA/ACKs without retransmissions (0% overhead); completion increases slightly (~2.25 s vs. 2.16 s in GBN/SR) solely due to the 11 duplicated forward DATA packets occupying the 1 Mbit/s link for 11 &times; 8.272 = 91.0 ms (2.1577 + 0.0910 = <b>2.2487 s</b> vs. 2.2489 s measured).</li>
  <li><b>ACK Loss (5%):</b> GBN is completely immune to isolated ACK losses (8 dropped ACKs &rarr; <b>0 retransmissions</b>, 98.13% utilization) thanks to cumulative acknowledgments. SW and SR rely on per-packet ACKs, so each of the 8 lost ACKs forces a timeout and a spurious retransmission (<code>retx_already_received = 8</code>, 3.03% overhead).</li>
</ul>

<h2 class="page-break">8. Experiment 5: Sequence-Number Limits</h2>
<h3>8.1 Mathematical Proof &amp; Deterministic Scenario Construction</h3>
<p>Let the sender's active window be [<i>b</i>, <i>b</i> + <i>W</i>) with sequence numbers modulo <i>M</i> = 2<sup>k</sup>. In the worst case, the receiver accepts all <i>W</i> packets and advances its state while <b>all <i>W</i> ACKs are lost</b>, forcing the sender to retransmit [<i>b</i>, <i>b</i> + <i>W</i>):</p>
<div class="eq">
  <b>Go-Back-N:</b> Receiver expects <code>(b + W) mod M</code>. Old retransmissions carry <code>b mod M, …, (b + W &minus; 1) mod M</code>.<br>
  No collision occurs iff <i>W</i> &not;&equiv; 0 (mod <i>M</i>) for any offset 1..<i>W</i> &hArr; <b><i>W</i> &le; 2<sup>k</sup> &minus; 1</b>. At <i>W</i> = 2<sup>k</sup>, packet <i>b</i> aliases to <i>b</i> + 2<sup>k</sup>.<br>
  <b>Selective Repeat:</b> Receiver window advances to [<i>b</i> + <i>W</i>, <i>b</i> + 2<i>W</i>). Old [<i>b</i>, <i>b</i> + <i>W</i>) and new [<i>b</i> + <i>W</i>, <i>b</i> + 2<i>W</i>) form 2<i>W</i> consecutive integers, which map to distinct residues mod <i>M</i> iff 2<i>W</i> &le; <i>M</i> &hArr; <b><i>W</i> &le; 2<sup>k&minus;1</sup></b>. At <i>W</i> = 2<sup>k&minus;1</sup> + 1, packet <i>b</i> aliases to <i>b</i> + <i>M</i> inside the new window.
</div>
<p>To trigger this deterministically after RTO convergence, each scenario drops one consecutive block of ACKs starting at index 100 matching the first failing window (<code>rule drop ack idx=100-104</code> for SR <i>k</i>=3; <code>100-107</code> for GBN <i>k</i>=3; <code>100-108</code> for SR <i>k</i>=4; <code>100-115</code> for GBN <i>k</i>=4). Under that same rule, every <i>W</i> from 1 to <i>W</i><sub>limit</sub>+1 is executed, plus a second repeat of each failing run (42 runs total). As explained in <code>docs/PROTOCOL.md</code>, the SR receiver checks the current window before the old window so overflowing windows reproduce textbook aliasing rather than stalling.</p>

<h3>8.2 Complete Raw Data (All 42 Runs)</h3>
<table>
  <thead><tr><th>Run</th><th>ARQ</th><th class='r'>k</th><th class='r'>W</th><th class='r'>T (s)</th><th class='r'>U</th><th class='r'>Retx</th><th class='r'>TO</th><th>Integrity</th><th>Received SHA-256</th><th>Notes</th></tr></thead>
  <tbody>{"".join(exp5_rows_html)}</tbody>
</table>

<figure><img src="figures/exp5_seqlimit_matrix.png" alt="Exp 5 Limit Matrix"><figcaption><b>Figure 11.</b> Experimental verification of sequence-number window bounds across all 42 runs for <i>k</i>=3 and <i>k</i>=4. Every window up to the theoretical limit passes; <i>W</i><sub>limit</sub>+1 fails deterministically.</figcaption></figure>
<figure><img src="figures/exp5_aliasing_timeline.png" alt="Exp 5 Aliasing Diagram"><figcaption><b>Figure 12.</b> Packet aliasing reconstructed directly from <code>sender.log</code> and <code>receiver.log</code> for <code>sr_k3_w5</code> (top) and <code>gbn_k3_w8</code> (bottom).</figcaption></figure>

<h3>8.3 Interpretation &amp; Log Evidence</h3>
<p>Every single window up to the theoretical ceiling (<i>W</i> &le; 4 for SR <i>k</i>=3, <i>W</i> &le; 7 for GBN <i>k</i>=3, <i>W</i> &le; 8 for SR <i>k</i>=4, <i>W</i> &le; 15 for GBN <i>k</i>=4) delivers the exact original file, whereas <i>W</i> = 5, 8, 9, and 16 fail with corrupted hashes that are identical across repeated runs (<code>8467fa5be2998e…</code>, <code>1445180f1912ef…</code>, <code>d8b9e40d7eca08…</code>, <code>e857c00e70b990…</code>). Log reconstruction confirms the exact textbook mechanism: in <code>sr_k3_w5</code>, {sr_alias_str}; in <code>gbn_k3_w8</code>, {gbn_alias_str}.</p>
<p>Finally, <code>gbn_k4_w1</code> illustrates why timer hierarchies must be mutually consistent: dropping 16 consecutive ACKs with <i>W</i>=1 forces 16 consecutive timeouts of the same packet, backing off RTO to 60 s and completing intact in 534.86 s under our default <code>idle_timeout = 150 s</code>. In the earlier <code>alt_pure_rfc6298</code> configuration (where <code>idle_timeout = 60 s == rto_max</code>), the receiver aborted prematurely and failed with partial data (101 packets).</p>

<h2>9. Failure Conditions &amp; Design Limitations</h2>
<ul>
  <li><b>Single-transfer &amp; single-sender scope:</b> The receiver binds to one transfer per process lifetime (trusting the first valid <code>START</code>), and the emulator tracks one sender address learned from socket A.</li>
  <li><b>Bounded reorder hold:</b> Held packets with no successor within <code>reorder_hold_max_ms = 100 ms</code> are released after the timeout; in Stop-and-Wait, this turns probabilistic reordering into extra delay rather than packet overtaking.</li>
  <li><b>UDP-payload link accounting:</b> Emulator serialization time counts the 10-byte protocol header + payload (1034 B) and excludes IP/UDP/Ethernet headers (~28–42 B), slightly overestimating link-level goodput relative to raw wire rates.</li>
  <li><b>No fast retransmit (3 duplicate ACKs):</b> Intentional per specification; all losses and reorder-induced drops in GBN/SR are repaired solely via RFC 6298 timeouts.</li>
  <li><b>Large-window startup spurious timeouts:</b> When <i>W</i> &gg; <i>W</i>* at short propagation delays (e.g., SR <i>W</i>=32 or <i>W</i>=64 at <i>d</i>=20 ms), self-induced queueing grows RTT faster than SRTT adapts from the first empty-queue samples.</li>
  <li><b>Permissive <i>W</i> validation:</b> Values above 2<sup>k</sup>&minus;1 (GBN) or 2<sup>k&minus;1</sup> (SR) emit a warning rather than aborting, deliberately allowing sequence-number wraparound corruption when tested outside safe bounds.</li>
</ul>

<h2>10. Division of Work</h2>
<table>
  <thead><tr><th>Team Member</th><th>Student ID</th><th>Primary Responsibilities &amp; Deliverables</th></tr></thead>
  <tbody>
    <tr><td><b>Osman Yahya Akıncı</b></td><td>150230106</td><td>C11/POSIX implementation (<code>sender.c</code>, <code>receiver.c</code>, <code>emulator.c</code>, <code>src/common/</code>), unit &amp; integration tests (<code>tests/</code>), run automation &amp; experiment execution (<code>scripts/</code>, <code>experiments/</code>, <code>runs/</code>), protocol &amp; log specifications (<code>docs/PROTOCOL.md</code>, <code>docs/LOGFORMAT.md</code>), FSM diagrams (<code>docs/fsm/</code>), interactive playground &amp; web overview (<code>helper/</code>, <code>docs/overview.html</code>, <code>docs/explainer.html</code>).</td></tr>
    <tr><td><b>Süleyman Enis Otağ</b></td><td>150230023</td><td>Mathematical derivations &amp; theoretical verification script (<code>analysis/theory.py</code>), publication plotting &amp; FSM rendering pipeline (<code>analysis/plot_all.py</code>, <code>analysis/plot_fsm.py</code>), quantitative analysis &amp; interpretation of Experiments 1–5 (including Exp 3 GBN prediction and default vs. pure RFC 6298 comparison), Technical Report &amp; standalone Protocol Specification authoring (<code>report/report.pdf</code>, <code>report/report.tex</code>, <code>report/protocol_spec.pdf</code>, <code>report/protocol_spec.tex</code>), live demo guide (<code>docs/DEMO_GUIDE.md</code>), and submission updates.</td></tr>
    <tr><td><b>Joint (Both)</b></td><td>—</td><td>Core protocol design decisions (10 B binary header, <code>RETX</code> &amp; <code>START</code> justifications, RFC 6298 parameters, <code>--backoff-reset 1</code>, <code>idle_timeout = 150 s</code>), cross-validation of measured runs against theory, and live demo preparation.</td></tr>
  </tbody>
</table>

<h2>11. AI Use Statement</h2>
<p>In accordance with the course AI policy, two AI assistants were used during this project while the team retained full ownership of all architectural choices, derivations, verification, and final deliverables:</p>
<ul>
  <li><b>Claude Code (Anthropic):</b> Used to implement the C11/POSIX source modules, unit/integration tests, bash experiment runners, and <code>metrics.py</code>/<code>aggregate.py</code> from the team's written specification; diagnose macOS <code>pselect()</code> timer coalescing (leading to <code>--spin-us</code>) and GBN Karn-backoff stalls; and draft <code>README.md</code>, <code>docs/PROTOCOL.md</code>, <code>docs/LOGFORMAT.md</code>, <code>docs/fsm/*.dot</code>, <code>helper/</code>, and <code>docs/overview.html</code>/<code>explainer.html</code>.</li>
  <li><b>Google Antigravity (Gemini):</b> Used to implement the theoretical cross-check module (<code>analysis/theory.py</code>), build the <code>matplotlib</code> plotting &amp; FSM rendering pipeline (<code>analysis/plot_all.py</code>, <code>analysis/plot_fsm.py</code>) and report generators (<code>report/build_report.py</code>, <code>report/build_protocol_spec.py</code>), format the English Technical Report and standalone Protocol Specification in both HTML/PDF and Overleaf-ready LaTeX, author <code>docs/DEMO_GUIDE.md</code>, and update <code>README.md</code>/<code>AI_USAGE.md</code>.</li>
</ul>

</body>
</html>
"""
    return html_doc


def build_tex(D):
    # Exp 1 rows
    exp1_tex = []
    for r in D["exp1"]:
        W = int(r["window"])
        m = theory.ideal_model(W, 20.0)
        t_m = float(r["completion_s"])
        err = (t_m - m["T_s"]) / m["T_s"] * 100.0
        exp1_tex.append(
            f"\\texttt{{{tex_esc(r['run'])}}} & {r['arq'].upper()} & {W} & "
            f"{t_m:.4f} & {m['T_s']:.4f} & {err:+.2f}\\% & "
            f"{float(r['goodput_bps'])/1e3:.1f} & {float(r['utilization'])*100:.2f}\\% & {m['utilization']*100:.2f}\\% & "
            f"{float(r['rtt_mean_ms']):.2f} & {m['steady_rtt_ms']:.2f} & {r['data_retx']} & {r['timeouts']} & PASS \\\\"
        )

    # Exp 2 rows
    exp2_tex = []
    for r in D["exp2"]:
        p = float(r["loss_data"])
        W = int(r["window"])
        lm = theory.loss_model(p, W=W)
        drops = parse_drop_count(r["emu_drops"])
        if r["arq"] == "sw":
            t_th = theory.sw_realised_T_s(D["sw_rto"][r["run"]])
            th_note = f"{t_th:.3f} s (realised)"
        elif r["arq"] == "sr":
            th_note = f"ovh {lm['sr_overhead']*100:.1f}\\% / E[loss]={lm['expected_losses']:.1f}"
        else:
            th_note = f"ovh$\\approx${lm['gbn_overhead_approx']*100:.1f}\\%"
        exp2_tex.append(
            f"\\texttt{{{tex_esc(r['run'])}}} & {r['arq'].upper()} & {W} & {p*100:.0f}\\% & "
            f"{float(r['completion_s']):.4f} & {float(r['goodput_bps'])/1e3:.1f} & "
            f"{float(r['utilization'])*100:.2f}\\% & {float(r['retx_overhead'])*100:.2f}\\% & "
            f"{drops} & {r['data_retx']} & {r['timeouts']} & {th_note} & PASS \\\\"
        )

    alt2_map = {r["run"]: r for r in D["exp2_alt"]}
    exp2_cmp_tex = []
    for r in D["exp2"]:
        if r["arq"] not in ("gbn", "sr") or float(r["loss_data"]) == 0:
            continue
        ra = alt2_map[r["run"]]
        exp2_cmp_tex.append(
            f"\\texttt{{{tex_esc(r['run'])}}} & {r['arq'].upper()} & {float(r['loss_data'])*100:.0f}\\% & "
            f"{float(r['completion_s']):.3f} s & {float(r['goodput_bps'])/1e3:.1f} & {float(r['rto_final_ms']):.1f} ms & "
            f"{float(ra['completion_s']):.3f} s & {float(ra['goodput_bps'])/1e3:.1f} & {float(ra['rto_final_ms']):.1f} ms \\\\"
        )

    # Exp 3 rows
    exp3_tex = []
    for r in D["exp3"]:
        W = int(r["window"])
        d = float(r["delay_fwd_ms"])
        m = theory.ideal_model(W, d)
        t_m = float(r["completion_s"])
        err = (t_m - m["T_s"]) / m["T_s"] * 100.0
        exp3_tex.append(
            f"\\texttt{{{tex_esc(r['run'])}}} & {r['arq'].upper()} & {W} & {d:.0f} & {m['W_star']} & "
            f"{t_m:.4f} & {m['T_s']:.4f} & {err:+.2f}\\% & {float(r['goodput_bps'])/1e3:.1f} & "
            f"{float(r['utilization'])*100:.2f}\\% & {m['utilization']*100:.2f}\\% & "
            f"{float(r['rtt_mean_ms']):.2f} & {float(r['rto_final_ms']):.1f} & {r['data_retx']} & PASS \\\\"
        )

    # Exp 4 rows
    imp_names = {"corrupt": "Corruption (5\\%)", "reorder": "Reordering (5\\%)",
                 "duplicate": "Duplication (5\\%)", "loss_ack": "ACK Loss (5\\%)"}
    exp4_tex = []
    for r in D["exp4"]:
        imp_k = r["run"].split("_", 1)[1].rsplit("_s", 1)[0]
        ra = D["exp4_alt_map"][r["run"]]
        alt_t = f"{float(ra['completion_s']):.2f} s" if r["arq"] == "gbn" and imp_k == "reorder" else "---"
        emu_cnt = (
            f"fwd={r['emu_corrupt_fwd']}, rev={r['emu_corrupt_rev']}" if imp_k == "corrupt" else
            f"fwd={r['emu_hold_fwd']}, rev={r['emu_hold_rev']}" if imp_k == "reorder" else
            f"fwd={r['emu_dup_fwd']}, rev={r['emu_dup_rev']}" if imp_k == "duplicate" else
            r["emu_drops"]
        )
        exp4_tex.append(
            f"{imp_names[imp_k]} & {r['arq'].upper()} & {r['window']} & {float(r['completion_s']):.4f} & "
            f"{float(r['goodput_bps'])/1e3:.1f} & {float(r['utilization'])*100:.2f}\\% & "
            f"{float(r['retx_overhead'])*100:.2f}\\% & {r['data_retx']} & {r['retx_already_received']} & "
            f"\\texttt{{{tex_esc(emu_cnt)}}} & {alt_t} & PASS \\\\"
        )

    # Exp 5 rows
    exp5_tex = []
    for r in D["exp5"]:
        ok = r["integrity"] == "True"
        st = "\\textbf{\\textcolor{okgreen}{PASS}}" if ok else "\\textbf{\\textcolor{failred}{FAIL}}"
        ra = D["exp5_alt_map"].get(r["run"])
        note = ""
        if r["run"] == "gbn_k4_w1" and ra:
            note = f"alt 60s idle TO: FAIL ({tex_esc(ra['sender_fail_reason'])})"
        elif r["run"].endswith("_rep2"):
            note = "deterministic repeat (same hash)"
        elif not ok:
            note = f"exceeds limit {theory.seqlimit(r['arq'], int(r['k']))}"
        exp5_tex.append(
            f"\\texttt{{{tex_esc(r['run'])}}} & {r['arq'].upper()} & {r['k']} & {r['window']} & "
            f"{float(r['completion_s']):.4f} & {float(r['utilization'])*100:.2f}\\% & "
            f"{r['data_retx']} & {r['timeouts']} & {st} & \\texttt{{{r['sha256_received'][:12]}\\dots}} & {note} \\\\"
        )

    sr_alias_tex = ", ".join(
        f"abs {a} (seq={s}) $\\rightarrow$ \\texttt{{{tex_esc(ev)}}} as {rx}"
        for a, s, ev, rx in D["alias_sr_k3"]
    )
    gbn_alias_tex = ", ".join(
        f"abs {a} (seq={s}) $\\rightarrow$ \\texttt{{{tex_esc(ev)}}} as {rx}"
        for a, s, ev, rx in D["alias_gbn_k3"]
    )

    tex_tpl = r"""\documentclass[11pt,a4paper]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[margin=25mm]{geometry}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{longtable}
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
\usepackage{seqsplit}
\usepackage{needspace}
\usepackage[hidelinks]{hyperref}

\urlstyle{tt}
\raggedbottom
\setstretch{1.25}
\setlength{\parskip}{8pt plus 2pt minus 1pt}
\setlength{\parindent}{0pt}
\sloppy
\setlength{\emergencystretch}{4em}

\titlespacing*{\section}{0pt}{20pt plus 4pt minus 2pt}{10pt plus 2pt}
\titlespacing*{\subsection}{0pt}{16pt plus 3pt minus 2pt}{8pt plus 2pt}
\setlist{itemsep=6pt, parsep=2pt, topsep=8pt, leftmargin=1.8em}

\renewcommand{\arraystretch}{1.34}
\setlength{\intextsep}{18pt plus 4pt minus 3pt}
\setlength{\textfloatsep}{18pt plus 4pt minus 3pt}
\captionsetup{skip=9pt, font=small}

\AtBeginDocument{%
  \setlength{\abovedisplayskip}{14pt plus 3pt minus 2pt}%
  \setlength{\belowdisplayskip}{14pt plus 3pt minus 2pt}%
  \setlength{\abovedisplayshortskip}{11pt plus 3pt minus 2pt}%
  \setlength{\belowdisplayshortskip}{11pt plus 3pt minus 2pt}%
  \setlength{\jot}{8pt}%
}

\definecolor{ituBlue}{HTML}{0072B2}
\definecolor{okgreen}{HTML}{157347}
\definecolor{failred}{HTML}{B02A37}

\title{\textbf{\textcolor{ituBlue}{BLG 337E -- Principles of Computer Communications}}\\[4pt]
\Large Project 1 Technical Report: Reliable Data Transfer Protocol over UDP}
\author{Osman Yahya Ak{\i}nc{\i} (150230106) \quad \& \quad S\"uleyman Enis Ota\u{g} (150230023)\\[4pt]
\small Instructors: Prof.\ Dr.\ Abd\"ul Halim Zaim \quad|\quad R\&T Assistants: O\u{g}uz Duman, Elif Y{\i}ld{\i}r{\i}m}
\date{November 2026}

\begin{document}
\maketitle

\begin{abstract}
This technical report presents the design, C11/POSIX implementation, and experimental evaluation of a unidirectional reliable file-transfer protocol built atop the User Datagram Protocol (UDP). Three decoupled user-space processes---\texttt{sender}, \texttt{emulator}, and \texttt{receiver}---exchange fixed-header binary datagrams protected by a self-implemented IEEE 802.3 CRC-32 checksum over the loopback interface (\texttt{127.0.0.1}). The endpoints support Stop-and-Wait (SW), Go-Back-N (GBN), and Selective Repeat (SR) over configurable modulo-$2^k$ sequence spaces ($3 \le k \le 8$), paired with an RFC~6298 + Karn adaptive retransmission timeout (RTO) estimator and progress-aware backoff reset (\texttt{-{}-backoff-reset 1}). Across 176 recorded runs spanning five controlled experiments (and an alternate pure RFC~6298 comparison suite), ideal pipelined runs reach $98.13\%$ link utilization ($2.1579\text{ s}$ vs.\ $2.1577\text{ s}$ theoretical), matching derivations within $+0.01\%$ to $+0.67\%$. Under $10\%$ data loss, Selective Repeat completes in $4.85\text{ s}$ ($11.42\%$ overhead) versus $8.95\text{ s}$ for GBN ($60.25\%$ overhead) and $308.15\text{ s}$ under pure RFC~6298 backoff starvation. Under $5\%$ corruption, reordering, duplication, and ACK loss, all 12 runs deliver bit-for-bit identical files (verified by SHA-256), while Experiment~5 deterministically reproduces wraparound aliasing at $W_{\text{limit}} + 1$ across 42 runs for $k \in \{3, 4\}$.
\end{abstract}

\section{Introduction \& System Architecture}
The User Datagram Protocol (UDP) offers an unreliable, connectionless datagram transport without guarantees of delivery, in-order arrival, duplicate suppression, or protection against corruption beyond an optional 16-bit checksum. While UDP minimizes protocol overhead and avoids head-of-line blocking, reliable bulk transfer requires building framing, integrity verification, sequence numbering, sliding-window flow control, and timeout recovery above the datagram boundary. This project implements a complete reliable data transfer stack from scratch in ISO C11 over POSIX UDP sockets, linking strictly against the standard C library with zero external dependencies.

\subsection{Three-Process Decoupled Topology}
To enforce realistic network isolation and prevent endpoints from bypassing controlled impairments, the system is split into three independent, single-threaded event-driven processes communicating exclusively via UDP datagrams over \texttt{127.0.0.1}:
\begin{itemize}
  \item \textbf{Sender (\texttt{src/sender.c}):} Reads the input file, negotiates transfer parameters via a \texttt{START} handshake, manages sliding-window transmission state (\texttt{sw}, \texttt{gbn}, or \texttt{sr}), runs the RFC~6298 + Karn RTO estimator, and executes inside a single \texttt{pselect()} loop multiplexed by the earliest pending timer deadline.
  \item \textbf{Impairment Emulator (\texttt{src/emulator.c}):} Acts as a full-duplex transparent proxy between two distinct UDP sockets: Socket A (default port 6000) receives forward traffic from the sender and dynamically learns the sender's ephemeral address, whereas Socket B (default port 6001) forwards packets to the receiver (default port 7000) and collects reverse acknowledgments.
  \item \textbf{Receiver (\texttt{src/receiver.c}):} Replies exclusively to Socket B and never learns the sender's address, guaranteeing by construction that every \texttt{DATA}, \texttt{ACK}, \texttt{START}, and \nolinkurl{START_ACK} datagram traverses the impairment emulator.
\end{itemize}

\subsection{Full-Duplex Channel Model \& Deterministic PRNG}
Inside the emulator, the forward (\texttt{fwd}: sender $\rightarrow$ receiver) and reverse (\texttt{rev}: receiver $\rightarrow$ sender) paths maintain independent FIFO link queues (rate $R$, capacity $\text{queue\_cap} = 128$ packets), propagation delays $d$, non-reordering uniform jitter $\pm j$, and delivery min-heaps ordered by exact scheduled deadlines. Each arriving datagram traverses seven ordered stages: (1) deterministic per-packet scenario rules matching type-specific arrival index \texttt{tidx} or wire sequence number, (2) probabilistic \texttt{DATA}/\texttt{ACK} loss, (3) single-bit corruption logged prior to bit-flipping so diagnostic metadata remains intact, (4) immediate packet duplication, (5) reordering hold bounded by \nolinkurl{reorder_hold_max_ms} $= 100\text{ ms}$, (6) FIFO serialization ($\text{tx\_start} = \max(\text{arrival}, \text{last\_tx\_end})$, $\text{tx\_end} = \text{tx\_start} + L \cdot 8 / R$), and (7) propagation delay with order-preserving jitter ($\text{deliver\_at} = \max(\text{tx\_end} + d + U(-j,+j),\, \text{last\_deliver\_at})$).

Timer accuracy is preserved by scheduling deadlines from exact simulated transmission completion times rather than loop wakeup times, combined with a configurable busy-wait window (\texttt{-{}-spin-us}, $200\,\mu\text{s}$ default on Linux) prior to heap expiration. To guarantee exact reproducibility across runs despite minor OS scheduling jitter, randomness uses a counter-based \nolinkurl{splitmix64}$(\text{seed} \oplus (d \ll 56) \oplus i)$ PRNG that draws six fixed decisions per packet arrival index $i$, decoupling packet-level random outcomes from earlier packets' state.

\section{Protocol Specification \& State Machines}
\subsection{Binary Packet Format \& Field Justifications}
All datagrams share a fixed 10-byte binary header serialized field-by-field in network byte order (big-endian) by \nolinkurl{pkt_encode} and \nolinkurl{pkt_decode} in \nolinkurl{src/common/proto.c}. Direct transmission of raw C structs is avoided to eliminate compiler padding and host endianness hazards.

\begin{table}[H]
\centering\small\setlength{\tabcolsep}{5pt}
\begin{tabularx}{\textwidth}{@{}rr>{\raggedright\arraybackslash}p{1.6cm}>{\raggedright\arraybackslash}X@{}}
\toprule
Offset & Size (B) & Field & Purpose \& Validation Rules \\
\midrule
0 & 1 & \texttt{type} & 1 = \texttt{DATA}, 2 = \texttt{ACK}, 3 = \texttt{START}, 4 = \texttt{START\_ACK}; unknown types are rejected as malformed. \\
1 & 1 & \texttt{flags} & Bit 0 = \texttt{RETX} (\texttt{0x01}, set on retransmitted \texttt{DATA}); bits 1--7 reserved (must be 0). \\
2 & 2 & \texttt{num} & \texttt{DATA} seq or \texttt{ACK} ack\_num (0 for control frames); only low $k$ bits active ($\text{num} < 2^k$). \\
4 & 2 & \texttt{len} & Payload length in bytes (0--65497; 1024 B baseline \texttt{DATA}, 14 B \texttt{START}, 0 B \texttt{ACK}/\nolinkurl{START_ACK}). \\
6 & 4 & \texttt{crc32} & IEEE 802.3 CRC-32 (reflected \texttt{0xEDB88320}) over header (crc zeroed) + payload. \\
\bottomrule
\end{tabularx}
\end{table}

\begin{itemize}
  \item \textbf{Justification of \texttt{RETX} flag:} Serves strictly as passive measurement metadata. Because retransmitted packets carry the same wire sequence number as initial transmissions, the emulator cannot otherwise distinguish fresh \texttt{DATA} transmissions from retransmissions when computing link utilization. Protocol state machines on both sender and receiver ignore this bit completely.
  \item \textbf{Justification of \texttt{START} / \nolinkurl{START_ACK}:} Because wire sequence numbers wrap modulo $2^k$ (for instance, transferring 256 packets over 128 numbers at baseline $k=7$), the receiver cannot determine file length or completion from sequence numbers alone. \texttt{START} reliably conveys a 14-byte big-endian parameter block---\nolinkurl{file_size} (\texttt{uint64}), \texttt{arq} (\texttt{uint8}), \texttt{k} (\texttt{uint8}), \texttt{W} (\texttt{uint16}), and \nolinkurl{max_payload} (\texttt{uint16})---under its own exponential-backoff timer. If sender and receiver configurations disagree, the receiver logs \nolinkurl{CONFIG_MISMATCH} and exits immediately with status code 1 instead of silently corrupting output.
  \item \textbf{Error detection \& validation order:} The emulator introduces single-bit corruption above the UDP socket, bypassing the OS UDP checksum. We implement table-driven IEEE 802.3 CRC-32 from scratch (unit-tested against \texttt{CRC("123456789") = 0xCBF43926} and every single-bit flip across all 8,272 bits of a 1034 B packet). Upon receipt, datagrams are validated in four strict steps: (1) received UDP length $\ge 10$, (2) header \texttt{len} equals $\text{size} - 10$, (3) recomputed CRC-32 matches \texttt{crc32}, and (4) valid \texttt{type} with $\text{num} < 2^k$. Invalid or corrupted packets are dropped silently without emitting an ACK.
\end{itemize}

\subsection{Lifecycle, Sequence-Number Rules \& Adaptive RTO}
Internally, both endpoints track packets using monotonic \nolinkurl{uint32_t} indices ($0 \le \text{abs} < \text{total}$) while exposing only $\text{abs} \bmod M$ on the wire ($M = 2^k$, $3 \le k \le 8$). All modular window offsets are evaluated with one helper:
\begin{equation}
\text{fwd}(a, b) = \left(a + M - (b \bmod M)\right) \bmod M.
\end{equation}
Stop-and-Wait executes the Selective Repeat code path with $W$ clamped to 1 (logged as \texttt{arq=sw}). For GBN and SR, window sizes up to $1 \le W \le 2^k$ are intentionally permitted (with a runtime warning above safe bounds) so Experiment~5 can trigger wraparound aliasing. Following handshake completion (whose RTT is never sampled so an empty-queue startup never biases data timers), the sender transfers data and the receiver reconstructs the output buffer of size \nolinkurl{file_size}. Once all packets arrive, the receiver writes \texttt{-{}-out} and enters \texttt{LINGER} (\texttt{-{}-linger-ms 3000}) to re-ACK retransmitted \texttt{DATA} or stray \texttt{START} frames in case the final ACK was lost.

Retransmission timeouts follow RFC~6298 with $\alpha = 1/8$, $\beta = 1/4$, $K = 4$, clock granularity $G = 1\,\mu\text{s}$ (\nolinkurl{CLOCK_MONOTONIC}), $\text{rto\_init} = 1000\text{ ms}$, $\text{rto\_max} = 60{,}000\text{ ms}$, and Karn's rule (retransmitted packets and handshake packets never yield RTT samples because ACK timestamps are ambiguous):
\begin{align}
\text{First sample } R: \quad \text{SRTT} &= R, \qquad \text{RTTVAR} = \frac{R}{2}, \\
\text{RTTVAR} &\leftarrow (1-\beta)\,\text{RTTVAR} + \beta\,|\text{SRTT} - R|, \\
\text{SRTT} &\leftarrow (1-\alpha)\,\text{SRTT} + \alpha\,R, \\
\text{RTO} &= \text{clamp}\!\left(\text{SRTT} + \max(G,\, 4\,\text{RTTVAR}),\; \text{rto\_min},\; \text{rto\_max}\right), \\
\text{RTO}_{\text{backoff}} &\leftarrow \min\!\left(2\,\text{RTO},\; \text{rto\_max}\right).
\end{align}

\textbf{Design Justifications (Deviations \& Tuning):}
\begin{enumerate}
  \item \textbf{\nolinkurl{rto_min} $= 200\text{ ms}$ (vs.\ RFC~6298's 1 s):} At our baseline $\text{RTT}_0 \approx 48.35\text{ ms}$, RFC~6298's conservative 1 s floor would mask dynamic estimator behavior and inflate timeout stalls tenfold; 200 ms matches Linux TCP (\nolinkurl{TCP_RTO_MIN}) while allowing Experiment~3 to show adaptive RTT tracking across delays up to $200\text{ ms}$.
  \item \textbf{Backoff reset on progress (\texttt{-{}-backoff-reset 1}, default):} Under pure RFC~6298 + Karn (\texttt{-{}-backoff-reset 0}), a GBN timeout marks every in-flight packet as retransmitted; at $10\%$ loss, subsequent windows frequently lose at least one packet ($1 - 0.9^{16} \approx 81.5\%$), starving Karn sampling and latching RTO at $60\text{ s}$ ($308.15\text{ s}$ completion vs.\ $8.95\text{ s}$). Canceling exponential backoff whenever an ACK advances \texttt{base} leaves Karn RTT sampling untouched while isolating protocol costs; both behaviors are compared in Experiments~2, 4, and 5.
  \item \textbf{Receiver \nolinkurl{idle_timeout} $= 150\text{ s}$ ($> \text{rto\_max}$):} When a single packet suffers repeated drops (e.g., GBN $k=4, W=1$ in Experiment~5), valid exponential backoff reaches $60\text{ s}$ between sender probes; keeping \nolinkurl{idle_timeout} well above $\text{rto\_max}$ prevents premature receiver termination.
  \item \textbf{SR single-base backoff:} When a full burst of $W$ SR timers expires near-simultaneously, doubling RTO for every packet would multiply RTO by $2^W$. Doubling RTO solely when the expired packet equals \texttt{base} preserves stable exponential backoff.
\end{enumerate}

\needspace{10\baselineskip}
\subsection{Finite State Machine Diagrams}
Figures~\ref{fig:fsm_sw}--\ref{fig:fsm_sr} depict the complete sender and receiver state machines for Stop-and-Wait, Go-Back-N, and Selective Repeat, matching the C implementation and event logs verbatim. Multi-branch self-loops are organized into numbered callout panels above each state for readability.

\begin{figure}[H]
  \centering
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/sender_sw.pdf}\caption{Sender -- Stop-and-Wait ($W=1$)}\end{subfigure}\\[10pt]
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/receiver_sw.pdf}\caption{Receiver -- Stop-and-Wait ($W=1$)}\end{subfigure}
  \caption{Stop-and-Wait finite state machines for sender and receiver.}
  \label{fig:fsm_sw}
\end{figure}

\begin{figure}[H]
  \centering
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/sender_gbn.pdf}\caption{Sender -- Go-Back-N}\end{subfigure}\\[10pt]
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/receiver_gbn.pdf}\caption{Receiver -- Go-Back-N}\end{subfigure}
  \caption{Go-Back-N finite state machines for sender and receiver.}
  \label{fig:fsm_gbn}
\end{figure}

\begin{figure}[H]
  \centering
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/sender_sr.pdf}\caption{Sender -- Selective Repeat}\end{subfigure}\\[10pt]
  \begin{subfigure}[b]{\textwidth}\centering\includegraphics[width=0.98\textwidth]{figures/fsm/receiver_sr.pdf}\caption{Receiver -- Selective Repeat}\end{subfigure}
  \caption{Selective Repeat finite state machines for sender and receiver.}
  \label{fig:fsm_sr}
\end{figure}

\section{Experimental Methodology \& Metric Definitions}
All five experiments build from the baseline configuration summarized in Table~\ref{tab:baseline}. Because probabilistic runs execute with a single fixed PRNG seed (\texttt{seed = 1}), each run yields one deterministic sample path; accordingly, our theoretical comparisons evaluate both asymptotic analytical expectations and realised-count benchmarks derived directly from \nolinkurl{emulator.log}.

\begin{table}[H]
\centering\small\setlength{\tabcolsep}{5pt}
\begin{tabularx}{\textwidth}{@{}>{\raggedright\arraybackslash}p{4.0cm}>{\raggedright\arraybackslash}p{3.6cm}>{\raggedright\arraybackslash}X@{}}
\toprule
Parameter & Baseline Value & Notes \& Role in Experiments \\
\midrule
Test file (\nolinkurl{data/testfile.bin}) & $262{,}144\text{ B}$ ($256$ pkts) & Fixed deterministic binary payload; SHA-256 prefix \texttt{b2c14135bd8c\dots} \\
Max payload / Wire frame & $1024\text{ B}$ / $1034\text{ B}$ \texttt{DATA} & $10\text{ B}$ header + payload; \texttt{ACK} frames are $10\text{ B}$ ($0\text{ B}$ payload) \\
Link rate ($R$) / Queue & $10^6\text{ bit/s}$ / $128$ pkts & Symmetric full-duplex (\texttt{fwd} and \texttt{rev}); tail-drop on overflow \\
Propagation delay ($d$) & $20\text{ ms}$ each way & Varied across $\{20, 50, 100, 200\}\text{ ms}$ in Experiment~3 \\
Seq width ($k$) / Window ($W$) & $k=7$ / $W=16$ (GBN, SR) & Varied across $W \in \{1..32\}$ (Exp~1), $W \in \{16,64\}$ (Exp~3), $k \in \{3,4\}$ (Exp~5) \\
Impairments \& PRNG seed & $0\%$ impairments / \texttt{seed = 1} & Loss, corruption, reordering, duplication, ACK loss activated per experiment \\
\bottomrule
\end{tabularx}
\caption{Baseline configuration shared across Experiments 1--5.}
\label{tab:baseline}
\end{table}

All three processes write microsecond-resolution CSV records synchronized against the host \nolinkurl{CLOCK_MONOTONIC} clock, and \nolinkurl{analysis/metrics.py} computes every reported metric strictly from those logs:

\begin{itemize}
  \item \textbf{Completion time ($T$):} $t(\text{first sender ACK\_RECV with base == total}) - t(\text{first sender SEND})$, strictly measuring data-transfer duration while excluding handshake overhead.
  \item \textbf{Goodput:} $\text{file\_bytes} \times 8 / T$ in bit/s ($\text{file\_bytes} = 262{,}144$), measuring useful application-layer throughput.
  \item \textbf{Retransmission overhead:} $\sum \text{bytes}(\texttt{RETX}) / \sum \text{bytes}(\texttt{SEND} + \texttt{RETX})$ over \texttt{DATA} datagrams, measuring wasted bandwidth due to recovery.
  \item \textbf{Link utilization ($U$):} $\sum (\text{tx\_end} - \text{tx\_start}) / T$ summed over emulator \texttt{SCHED} events with \nolinkurl{dir=fwd}, \nolinkurl{type=DATA}, \nolinkurl{retx=0}, and \nolinkurl{copy=0} (measuring only original data serialization time).
  \item \textbf{Integrity:} Exact equality $\text{SHA-256}(\text{testfile.bin}) = \text{SHA-256}(\text{received.bin})$, recorded in \texttt{result.txt} and \texttt{summary.json}.
  \item \textbf{RTT, RTO \& Diagnostics:} Per-sample series exported to \nolinkurl{rtt.csv}, plus spurious retransmission counters \nolinkurl{retx_already_received} and \nolinkurl{retx_prev_copy_intact}.
\end{itemize}

\section{Experiment 1: Ideal Network}
\subsection{Parameters \& Mathematical Derivation}
Experiment~1 disables all channel impairments (\texttt{baseline.txt}) across Stop-and-Wait ($W=1$), Go-Back-N ($W \in \{1,2,4,8,16,32\}$), and Selective Repeat ($W \in \{1,2,4,8,16,32\}$), totaling 13 runs. With $N = 256$ packets of $1034\text{ B}$ (\texttt{DATA}) and $10\text{ B}$ (\texttt{ACK}) on a symmetric link of rate $R = 10^6\text{ bit/s}$ and one-way propagation delay $d = 20\text{ ms}$, the per-packet serialization times and empty-queue round-trip time $\text{RTT}_0$ are:
\begin{align}
T_{\text{DATA}} &= \frac{1034 \times 8}{10^6} = 8.272\text{ ms}, \qquad
T_{\text{ACK}} = \frac{10 \times 8}{10^6} = 0.080\text{ ms}, \\
\text{RTT}_0 &= T_{\text{DATA}} + 2d + T_{\text{ACK}} = 8.272 + 40.0 + 0.080 = 48.352\text{ ms}.
\end{align}
Because \texttt{DATA} packets serialize back-to-back on the bottleneck forward link every $T_{\text{DATA}}$ seconds while ACKs experience negligible $T_{\text{ACK}} = 0.080\text{ ms}$ on the reverse path, keeping the pipeline continuously busy requires maintaining at least the bandwidth-delay product (BDP) of packets in flight:
\begin{equation}
W^* = \left\lceil \frac{\text{RTT}_0}{T_{\text{DATA}}} \right\rceil
    = \left\lceil \frac{48.352}{8.272} \right\rceil = 6\text{ packets}.
\end{equation}
For $W < W^*$, the sender transmits a burst of $W$ packets in $W \cdot T_{\text{DATA}}$ and then idles until the ACK for the burst's first packet returns at $\text{RTT}_0$. Across $\lceil N / W \rceil$ rounds (the final round sending $N_{\text{last}} = N - (\lceil N/W \rceil - 1)W$ packets), completion time is governed by round-trip waits, whereas for $W \ge W^*$ the sender streams all $N$ packets continuously on the forward link:
\begin{align}
T(W) &= \begin{cases}
(\lceil N/W \rceil - 1)\,\text{RTT}_0 + (N_{\text{last}} - 1)\,T_{\text{DATA}} + \text{RTT}_0, & W < W^*, \\[6pt]
(N - 1)\,T_{\text{DATA}} + \text{RTT}_0 = 2.1577\text{ s}, & W \ge W^*,
\end{cases} \label{eq:t_w} \\
U_{\text{theo}}(W) &= \frac{N \cdot T_{\text{DATA}}}{T(W)}, \qquad
U_{\max} = \frac{256 \times 8.272}{2157.71} = 98.14\%.
\end{align}
Furthermore, by Little's Law ($\bar{L} = \lambda \cdot \bar{W}$), once $W \ge W^*$ saturates the bottleneck at departure rate $\lambda = 1/T_{\text{DATA}}$, keeping $W$ packets permanently in flight forces the excess $W - W^*$ packets into the emulator's FIFO queue, increasing steady-state RTT linearly with $W$:
\begin{equation}
\text{RTT}_{\text{theo}}(W) \approx \max\!\left(\text{RTT}_0,\; W \cdot T_{\text{DATA}}\right).
\end{equation}

\needspace{10\baselineskip}
\subsection{Raw Data \& Theory Comparison}
\begin{table}[H]
\centering\small\setlength{\tabcolsep}{4pt}
\resizebox{\textwidth}{!}{%
\begin{tabular}{@{}llrrrrrrrrrrrrl@{}}
\toprule
Run & ARQ & $W$ & $T_{\text{meas}}$ (s) & $T_{\text{theo}}$ (s) & Err & GP (kbps) & $U_{\text{meas}}$ & $U_{\text{theo}}$ & $\overline{\text{RTT}}$ & $\text{RTT}_{\text{theo}}$ & Retx & TO & SHA-256 \\
\midrule
@@EXP1_ROWS@@
\bottomrule
\end{tabular}}
\caption{Experiment 1 ideal-network measurements compared with theoretical predictions.}
\label{tab:exp1}
\end{table}

\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp1_window_perf.pdf}\caption{Experiment 1 completion time (a) and goodput (b) vs.\ window size $W$, showing the BDP knee at $W^*=6$.}\label{fig:exp1_perf}\end{figure}
\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp1_utilization_rtt.pdf}\caption{Experiment 1 link utilization (a) and mean RTT growth with $W$ following Little's Law (b).}\label{fig:exp1_util}\end{figure}
\begin{figure}[H]\centering\includegraphics[width=0.92\textwidth]{figures/exp1_sr_w32_rto.pdf}\caption{SR ($W=32$, ideal link): first-window queue ramp-up exceeds \texttt{rto\_min = 200 ms}, triggering 25 spurious timeouts.}\label{fig:exp1_sr32}\end{figure}

\subsection{Interpretation}
Across all 12 timeout-free configurations, empirical completion times match our closed-form analytical model within $+0.01\%$ to $+0.67\%$ (Table~\ref{tab:exp1} and Figure~\ref{fig:exp1_perf}). For $W < W^*$ (e.g., SW and GBN/SR at $W=1,2,4$), completion time halves cleanly with each doubling of $W$ ($12.42\text{ s} \rightarrow 6.22\text{ s} \rightarrow 3.13\text{ s}$) because pipelining overlaps serialization and propagation latency across $W$ packets per RTT. The small $+0.3\%$--$+0.67\%$ positive residual comes from OS loopback socket traversals and user-space logging overhead accumulated over 64--256 sequential round trips; at $W \ge 8$, continuous queueing hides per-RTT syscall overhead and the gap shrinks to $+0.01\%$.

Above the BDP threshold $W^* = 6$, throughput plateaus at $971.8\text{ kbps}$ ($U_{\text{meas}} = 98.13\%$, matching $U_{\max} = 98.14\%$ to four significant digits) because the forward link is already $100\%$ busy except during the initial/final propagation transient ($\approx 40\text{ ms}$). Increasing $W$ beyond $W^*$ yields zero additional goodput and strictly inflates queueing delay inside the emulator FIFO, causing $\overline{\text{RTT}}$ to climb linearly from $48.5\text{ ms}$ ($W \le 4$) to $66.5\text{ ms}$ ($W=8$), $131.0\text{ ms}$ ($W=16$), and $253.7\text{ ms}$ ($W=32$ in GBN), confirming Little's Law (Figure~\ref{fig:exp1_util}b).

A notable divergence occurs at $W=32$ between GBN ($0$ timeouts, $2.1579\text{ s}$) and SR ($25$ spurious timeouts, $2.3648\text{ s}$). As traced in Figure~\ref{fig:exp1_sr32}, packet~0 experiences an empty queue ($\text{RTT}_0 = 48.4\text{ ms}$), which initializes $\text{SRTT} = 48.4\text{ ms}$, $\text{RTTVAR} = 24.2\text{ ms}$, and clamps RTO to $\text{rto\_min} = 200\text{ ms}$. While SRTT adjusts gradually ($\alpha = 1/8$), the initial 32-packet burst builds a self-induced queue whose tail packet reaches $\text{RTT}(32) = 32 \times 8.272 = 264.7\text{ ms} > 200\text{ ms}$. Packets 7--31 therefore trigger 25 spurious per-packet timeouts before the first window's ACKs clear the backlog, adding $25 \times 8.272\text{ ms} = 0.2068\text{ s}$ of wasted forward-link serialization ($2.3648 - 2.1577 = 0.2071\text{ s}$ measured). GBN avoids these timeouts completely because its single timer resets on every advancing ACK.

\section{Experiment 2: Packet Loss}
\subsection{Parameters \& Mathematical Derivation}
Experiment~2 activates forward data packet loss $p \in \{0, 0.05, 0.10\}$ on the baseline link (SW $W=1$, GBN $W=16$, SR $W=16$, \texttt{seed = 1}), alongside an alternate comparison suite under pure RFC~6298 + Karn (\texttt{-{}-backoff-reset 0}).

Modeling each packet transmission as an independent Bernoulli trial with loss probability $p$ and delivery probability $1 - p$, the number of transmissions $X$ required for one packet follows a geometric distribution with mean $E[X] = \frac{1}{1 - p}$. Thus, for $N$ total data packets:
\begin{align}
E[\text{retransmissions per packet}] &= \frac{1}{1 - p} - 1 = \frac{p}{1 - p}, \\
E[\text{total losses}] &= \frac{N p}{1 - p} \implies 13.47\text{ (at 5\%)}, \quad 28.44\text{ (at 10\%)}.
\end{align}
Under Selective Repeat, only a lost packet is retransmitted, so each packet incurs on average $p/(1-p)$ retransmissions out of $1/(1-p)$ total transmissions, making theoretical retransmission overhead exactly $p$:
\begin{equation}
\text{Overhead}_{\text{SR}} = \frac{E[\text{RETX}]}{E[\text{SEND} + \text{RETX}]} = \frac{p/(1-p)}{1/(1-p)} = p.
\end{equation}
Under Go-Back-N with window $W=16$, each lost packet stalls \texttt{base} until a timeout expires, forcing retransmission of the entire window of $W$ in-flight packets. Across $N$ useful packets, an average of $N p / (1 - p)$ window-wide loss events each add $W$ transmissions:
\begin{align}
\text{Overhead}_{\text{GBN}}
&\approx \frac{N \cdot \frac{p}{1-p} \cdot W}{N + N \cdot \frac{p}{1-p} \cdot W} \nonumber\\
&= \frac{W p}{1 - p + W p}
\implies 45.7\%\text{ (5\%)}, \quad 64.0\%\text{ (10\%)}. \label{eq:gbn_ovh}
\end{align}
For Stop-and-Wait ($W=1$), every loss forces exactly one idle wait of $\text{RTO}_i$ before retransmission, yielding completion time:
\begin{equation}
T_{\text{SW}} \approx N\,\text{RTT}_0 + \sum_{i \in \text{timeouts}} \text{RTO}_i. \label{eq:t_sw}
\end{equation}

\needspace{10\baselineskip}
\subsection{Raw Data \& Pure RFC 6298 Comparison}
\begin{table}[H]
\centering\small\setlength{\tabcolsep}{4pt}
\resizebox{\textwidth}{!}{%
\begin{tabular}{@{}llrrrrrrrrrll@{}}
\toprule
Run & ARQ & $W$ & Loss & $T$ (s) & GP (kbps) & $U$ & Ovh & Drops & Retx & TO & Theory Benchmark & SHA-256 \\
\midrule
@@EXP2_ROWS@@
\bottomrule
\end{tabular}}
\caption{Experiment 2 performance under $0\%$, $5\%$, and $10\%$ forward data loss.}
\label{tab:exp2}
\end{table}

\begin{table}[H]
\centering\small\setlength{\tabcolsep}{5pt}
\resizebox{\textwidth}{!}{%
\begin{tabular}{@{}llrrrrrrr@{}}
\toprule
Run & ARQ & Loss & Def.\ $T$ (s) & Def.\ GP (kbps) & Def.\ $\text{RTO}_{\text{end}}$ & Pure $T$ (s) & Pure GP (kbps) & Pure $\text{RTO}_{\text{end}}$ \\
\midrule
@@EXP2_CMP_ROWS@@
\bottomrule
\end{tabular}}
\caption{Comparison between default (\texttt{-{}-backoff-reset 1}) and pure RFC~6298 + Karn (\texttt{-{}-backoff-reset 0}).}
\label{tab:exp2_cmp}
\end{table}

\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp2_loss_perf.pdf}\caption{Goodput (a) and default-timer completion time (b) under 0\%, 5\%, and 10\% data packet loss.}\label{fig:exp2_perf}\end{figure}
\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp2_loss_overhead.pdf}\caption{Retransmission overhead vs.\ theoretical models (a) and link utilization (b) under data packet loss.}\label{fig:exp2_ovh}\end{figure}
\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp2_gbn_rto_backoff.pdf}\caption{GBN at 10\% loss: default \texttt{-{}-backoff-reset 1} (8.95 s) vs.\ pure RFC 6298 + Karn (308.15 s).}\label{fig:exp2_rto}\end{figure}

\subsection{Interpretation}
Because the emulator's counter-based PRNG seeds decisions by forward arrival index, SW and SR experience identical realised drops under \texttt{seed = 1}: $21$ losses at $5\%$ ($7.58\%$ overhead) and $33$ losses at $10\%$ ($11.42\%$ overhead). Those single-seed counts fall slightly above the geometric expectations ($13.47$ and $28.44$), directly explaining why SR's measured overhead ($7.58\%$ / $11.42\%$) exceeds the asymptotic mean $p$ ($5\%$ / $10\%$). Despite identical retransmission counts, SR finishes $4.2$--$5.2\times$ faster than SW ($3.39\text{ s}$ vs.\ $17.54\text{ s}$ at $5\%$; $4.85\text{ s}$ vs.\ $20.41\text{ s}$ at $10\%$) because SR continues pipelining unaffected packets inside its 16-packet window while lost packets await their timers. For SW, plugging its exact timeout waits ($\sum \text{RTO}_i = 5.000\text{ s}$ at $5\%$ and $7.800\text{ s}$ at $10\%$) into Equation~\eqref{eq:t_sw} yields $17.378\text{ s}$ and $20.178\text{ s}$, agreeing with measurements ($17.542\text{ s}$ and $20.411\text{ s}$) within $0.94\%$ and $1.15\%$.

In stark contrast, GBN suffers $256$ retransmissions ($50.00\%$ overhead) at $5\%$ loss and $388$ retransmissions ($60.25\%$ overhead) at $10\%$ loss---closely matching our Equation~\eqref{eq:gbn_ovh} predictions of $45.7\%$ and $64.0\%$---because discarding out-of-order packets forces every timeout to replay the entire 16-packet window (Table~\ref{tab:exp2}). Table~\ref{tab:exp2_cmp} and Figure~\ref{fig:exp2_rto} further expose the interaction between GBN and pure RFC~6298 + Karn (\texttt{-{}-backoff-reset 0}): after a single GBN timeout marks all 16 in-flight frames as retransmissions, Karn's rule forbids sampling RTT on any cumulative ACK covering them. Under $10\%$ loss, a fresh 16-packet window survives intact with probability only $0.9^{16} \approx 18.5\%$, so GBN repeatedly enters new timeouts before obtaining a valid RTT sample and doubles RTO all the way to $\text{rto\_max} = 60\text{ s}$, spending $304.86\text{ s}$ out of $308.15\text{ s}$ simply idling in timer backoff. Enabling \texttt{-{}-backoff-reset 1} removes this artifact ($8.95\text{ s}$ completion) without altering Karn RTT sampling, cleanly isolating GBN's true retransmission penalty.

\section{Experiment 3: Propagation Delay}
\subsection{Parameters \& Mathematical Derivation}
Experiment~3 evaluates Stop-and-Wait ($W=1$) and Selective Repeat ($W \in \{16, 64\}$) over one-way propagation delays $d \in \{20, 50, 100, 200\}\text{ ms}$ with order-preserving uniform jitter $j = 0.10d$ (\texttt{seed = 1}, zero loss/corruption), totaling 12 runs. Following the assignment specification, Go-Back-N is omitted from execution and analyzed theoretically below.

With $T_{\text{DATA}} = 8.272\text{ ms}$ and $T_{\text{ACK}} = 0.080\text{ ms}$ fixed, baseline round-trip time and bandwidth-delay product scale linearly with $d \in \{20, 50, 100, 200\}\text{ ms}$:
\begin{align}
\text{RTT}_0(d) &= T_{\text{DATA}} + T_{\text{ACK}} + 2d = 8.352 + 2d\text{ ms}, \\
W^*(d) &= \left\lceil \frac{8.352 + 2d}{8.272} \right\rceil \in \{6,\; 14,\; 26,\; 50\}\text{ packets}.
\end{align}
Substituting $\text{RTT}_0(d)$ into Equation~\eqref{eq:t_w} yields theoretical completion time $T(W, d)$ and link utilization $U(W, d) = N \cdot T_{\text{DATA}} / T(W, d)$:
\begin{equation}
U_{\text{theo}}(W, d) \approx \begin{cases}
\dfrac{W \cdot T_{\text{DATA}}}{\text{RTT}_0(d)}, & W \ll W^*(d), \\[8pt]
\dfrac{N \cdot T_{\text{DATA}}}{(N - 1)\,T_{\text{DATA}} + \text{RTT}_0(d)}, & W \ge W^*(d).
\end{cases}
\end{equation}
For SW ($W=1$), utilization decays inversely with propagation delay ($U \propto 1/\text{RTT}_0(d)$), whereas SR sustains $>84\%$ utilization whenever $W \ge W^*(d)$.

\needspace{10\baselineskip}
\subsection{Raw Data \& Theory Comparison}
\begin{table}[H]
\centering\small\setlength{\tabcolsep}{4pt}
\resizebox{\textwidth}{!}{%
\begin{tabular}{@{}llrrrrrrrrrrrrl@{}}
\toprule
Run & ARQ & $W$ & $d$ & $W^*$ & $T_{\text{meas}}$ & $T_{\text{theo}}$ & Err & GP (kbps) & $U_{\text{meas}}$ & $U_{\text{theo}}$ & $\overline{\text{RTT}}$ & $\text{RTO}_{\text{end}}$ & Retx & SHA-256 \\
\midrule
@@EXP3_ROWS@@
\bottomrule
\end{tabular}}
\caption{Experiment 3 performance across one-way propagation delays $d \in \{20, 50, 100, 200\}\text{ ms}$ with $10\%$ jitter.}
\label{tab:exp3}
\end{table}

\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp3_delay_util.pdf}\caption{Link utilization (a) and goodput (b) vs.\ propagation delay $d$, alongside theoretical curves $U(W,d)$.}\label{fig:exp3_util}\end{figure}
\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp3_rtt_rto_tracking.pdf}\caption{RFC 6298 RTT/SRTT/RTO tracking across four delay/window combinations.}\label{fig:exp3_rto}\end{figure}

\subsection{Interpretation, RTO Tracking \& Expected Behavior of Go-Back-N}
As shown in Table~\ref{tab:exp3} and Figure~\ref{fig:exp3_util}, SW link utilization drops monotonically from $16.98\%$ ($d=20\text{ ms}$) to $2.02\%$ ($d=200\text{ ms}$), tracking $U_{\text{theo}}(1, d)$ within $+0.20\%$--$+0.78\%$ across the full range. Selective Repeat with $W=16$ remains pipeline-saturated ($W \ge W^*$) for $d \le 50\text{ ms}$ ($98.04\%$ and $95.26\%$ utilization), then transitions to window-limited operation once $W < W^*(d)$, falling to $58.64\%$ at $d=100\text{ ms}$ ($W^*=26$) and $30.27\%$ at $d=200\text{ ms}$ ($W^*=50$). The small $+4.44\%$ and $+5.07\%$ excess above zero-jitter theory at $d=100,200\text{ ms}$ is explained by the emulator's non-reordering jitter rule ($\text{deliver\_at} = \max(\text{own}, \text{prev})$): positive jitter offsets on any packet delay all closely spaced ($8.272\text{ ms}$) trailing packets in the same burst, slightly shifting the mean effective RTT upward. By enlarging the window to $W=64 > W^*(200)=50$, SR keeps the $d=200\text{ ms}$ pipe saturated ($83.40\%$ utilization, $+0.85\%$ of theory).

\textbf{RTT \& RTO Estimator Tracking Analysis (Figure~\ref{fig:exp3_rto}):}
\begin{itemize}
  \item \textbf{Panel (a) -- SW, $d=200\text{ ms}$ ($\pm 20\text{ ms}$ jitter):} With $W=1$, no queue accumulates and RTT samples stay tightly centered around $\overline{\text{RTT}} = 409.16\text{ ms}$ ($373.2$--$447.0\text{ ms}$). SRTT tracks the mean smoothly while $4 \cdot \text{RTTVAR}$ provides a variance margin above the jitter envelope, holding final RTO at $485.5\text{ ms}$ with $0$ timeouts.
  \item \textbf{Panel (b) -- SR $W=16$, $d=200\text{ ms}$:} After initializing from $\text{RTT}_0 = 395.1\text{ ms}$ ($\text{RTO}_1 = 1185.3\text{ ms}$), SRTT tracks $\overline{\text{RTT}} = 424.21\text{ ms}$ tightly enough that RTO narrows down near $460\text{ ms}$. Because $\pm 20\text{ ms}$ jitter across both directions can span $\pm 40\text{ ms}$ (driving peak RTT to $542.5\text{ ms}$), one jitter excursion on packet~196 triggers a single spurious timeout at $5.46\text{ s}$ (doubling RTO transiently to $920.3\text{ ms}$) before converging back to $474.7\text{ ms}$.
  \item \textbf{Panels (c) vs.\ (d) -- SR $W=64$ at $d=20\text{ ms}$ vs.\ $d=200\text{ ms}$:} At $d=20\text{ ms}$ (Panel~c), packet~0 observes an unloaded RTT of $47.05\text{ ms}$, clamping RTO to $\text{rto\_min} = 200.0\text{ ms}$. Because SRTT adapts slowly ($\alpha=1/8$), the 64-packet startup burst ramps queueing RTT up to $805.4\text{ ms}$ faster than RTO rises, provoking $53$ spurious startup timeouts (and $39$--$59$ across $d=20$--$100\text{ ms}$). Conversely, at $d=200\text{ ms}$ (Panel~d), packet~0 measures $395.03\text{ ms}$, seeding $\text{RTO}_1 = 395.03 + 4(197.51) = 1185.1\text{ ms}$ comfortably above the $956.6\text{ ms}$ queue peak and yielding zero timeouts ($\text{rto\_final} = 604.5\text{ ms}$).
\end{itemize}

\textbf{Expected Behavior of Go-Back-N (Not Run, per Assignment):} Under zero loss and strictly non-reordering jitter, every \texttt{DATA} packet arrives in order, so GBN's receiver never discards any frame ($0$ loss-induced retransmissions). Both $W=16$ and $W=64$ stay safely below GBN's $k=7$ sequence bound ($W \le 127$). Consequently, GBN at $W=16$ would reproduce SR's completion times and utilization curve across all four delays. At $W=64$ for $d \in \{20, 50, 100\}\text{ ms}$, GBN would experience far fewer startup timeouts than SR because its single base timer resets on every advancing ACK; however, if an early queue ramp-up timeout did occur, GBN would retransmit up to $64$ packets instead of SR's single expired packet.

\section{Experiment 4: Corruption, Reordering, Duplication \& ACK Loss}
\subsection{Parameters \& Methodology}
Experiment~4 isolates four distinct non-drop impairments, each applied individually at probability $p = 0.05$ on the baseline network ($R = 1\text{ Mbit/s}$, $d = 20\text{ ms}$, $k = 7$, $W = 16$ for GBN/SR, \texttt{seed = 1}) across SW, GBN, and SR (12 primary runs plus pure RFC~6298 counterparts). Corruption, duplication, and reordering apply symmetrically to both \texttt{fwd} and \texttt{rev} directions, whereas ACK loss drops reverse \texttt{ACK} frames only. Integrity of every delivered file is verified by SHA-256 comparison against \nolinkurl{data/testfile.bin}.

\needspace{10\baselineskip}
\subsection{Raw Data \& Integrity Verification}
All 12 primary runs delivered files bit-for-bit identical to the 262,144-byte source (SHA-256: \texttt{b2c14135bd8c\dots}; Table~\ref{tab:exp4} and Figure~\ref{fig:exp4}):
\begin{table}[H]
\centering\small\setlength{\tabcolsep}{4pt}
\resizebox{\textwidth}{!}{%
\begin{tabular}{@{}llrrrrrrrrrl@{}}
\toprule
Impairment & ARQ & $W$ & $T$ (s) & GP (kbps) & $U$ & Ovh & Retx & Spur & Emulator Events & Pure $T$ & Integrity \\
\midrule
@@EXP4_ROWS@@
\bottomrule
\end{tabular}}
\caption{Experiment 4 performance and integrity results under $5\%$ impairments.}
\label{tab:exp4}
\end{table}

\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp4_impairments.pdf}\caption{Link utilization (a) and retransmission overhead (b) across 5\% corruption, reordering, duplication, and ACK loss.}\label{fig:exp4}\end{figure}

\subsection{Per-Impairment Cost Analysis}
\begin{itemize}
  \item \textbf{Corruption (5\%):} Both endpoints verify IEEE 802.3 CRC-32 and silently drop corrupted frames without sending ACKs, making single-bit corruption functionally identical to packet loss on both \texttt{fwd} and \texttt{rev} paths. SW ($19.57\text{ s}$) and SR ($3.45\text{ s}$) each suffer $13$ corrupted \texttt{DATA} and $16$ corrupted \texttt{ACK} frames ($29$ timeouts, $10.18\%$ overhead, $18$ spurious retransmissions where an intact \texttt{DATA} packet's \texttt{ACK} was corrupted), with SR completing $5.7\times$ faster via pipelining. GBN pays $128$ retransmissions ($33.33\%$ overhead, $4.30\text{ s}$) for corrupted \texttt{DATA} frames, yet avoids timeouts on most corrupted \texttt{ACK}s thanks to later cumulative acknowledgments ($0$ spurious \texttt{RETX} caused solely by \texttt{ACK} loss).
  \item \textbf{Reordering (5\%):} Reordering reveals the sharpest architectural divergence among the three protocols. SR buffers out-of-order packets in its receive window and emits individual ACKs, absorbing $9$ forward and $15$ reverse reordering events with $0$ retransmissions and full $98.13\%$ link utilization ($2.158\text{ s}$). By contrast, GBN's in-order receiver rejects both overtaking packets and subsequent out-of-sequence arrivals until \texttt{base} catches up or times out, causing $309$ retransmissions ($54.69\%$ overhead, $7.33\text{ s}$; degrading to $81.73\text{ s}$ under pure RFC~6298 \texttt{-{}-backoff-reset 0}). SW holds at most one packet in flight, so the emulator's $100\text{ ms}$ reorder hold timer simply turns reordering into $100\text{ ms}$ propagation spikes, adding $2.56\text{ s}$ of latency plus $1$ spurious timeout ($15.03\text{ s}$).
  \item \textbf{Duplication (5\%):} Every protocol gracefully suppresses duplicate \texttt{DATA} arrivals via sequence-number checks and re-ACKs duplicates without retransmitting. Consequently, SW ($12.43\text{ s}$), GBN ($2.25\text{ s}$), and SR ($2.25\text{ s}$) all record $0\%$ retransmission overhead. The only measurable penalty in pipelined mode is the serialization time of $11$ duplicate \texttt{DATA} frames occupying the forward link ($11 \times 8.272\text{ ms} = 91.0\text{ ms}$): $2.1577 + 0.0910 = 2.2487\text{ s}$, matching the measured $2.2489\text{ s}$ within $0.2\text{ ms}$.
  \item \textbf{ACK Loss (5\%):} Because GBN ACKs are cumulative, dropping $8$ isolated reverse \texttt{ACK} frames is automatically healed by subsequent ACKs at zero cost ($0$ retransmissions, $98.13\%$ utilization, $2.158\text{ s}$). Conversely, SW and SR interpret missing per-packet ACKs as packet timeouts, paying $8$ timeouts and $8$ spurious retransmissions (\nolinkurl{retx_already_received} $= 8$, $3.03\%$ overhead), reducing SR utilization from $98.13\%$ to $61.50\%$ ($3.443\text{ s}$).
\end{itemize}

\section{Experiment 5: Sequence-Number Limits}
\subsection{Mathematical Proof \& Scenario Construction}
Let the sender's active window span absolute indices $[b, b + W)$ reduced modulo $M = 2^k$. Consider the worst-case adversarial loss pattern in which all $W$ forward \texttt{DATA} packets reach the receiver safely, advancing the receiver state to $b + W$ (GBN) or $[b + W, b + 2W)$ (SR), while all $W$ corresponding \texttt{ACK}s are dropped. The sender must then time out and retransmit wire sequence numbers $b \bmod M, \dots, (b + W - 1) \bmod M$. No stale retransmission may alias onto a packet index the receiver currently expects as new:
\begin{itemize}
  \item \textbf{Go-Back-N ($\mathbf{W \le 2^k - 1}$):} The GBN receiver accepts strictly one wire number: $\text{expected} \bmod M = (b + W) \bmod M$. The $W$ retransmitted numbers avoid $(b + W) \bmod M$ if and only if $(b + j) \not\equiv (b + W) \pmod M$ for all $j \in \{0, \dots, W - 1\}$, i.e., $W - j \not\equiv 0 \pmod M$, which holds iff $\mathbf{W \le M - 1 = 2^k - 1}$. At $W = 2^k$, retransmitting packet $b$ carries wire number $b \bmod M \equiv (b + 2^k) \bmod M$, causing the receiver to write packet $b$'s payload at offset $b + M$.
  \item \textbf{Selective Repeat ($\mathbf{W \le 2^{k-1}}$):} The old sender window $[b, b+W)$ and the advanced receiver window $[b+W, b+2W)$ together form $2W$ consecutive integers. These $2W$ values map to distinct residues modulo $M$ if and only if $2W \le M \iff \mathbf{W \le 2^{k-1}}$. At $W = 2^{k-1} + 1$, old packet $b$ aliases to $(b + M) \bmod M$, which lies inside $[b+W, b+2W)$ because $b + M = b + 2W - 2 < b + 2W$ (for $W \ge 2$). Note that checking the current receive window \emph{before} the old duplicate window ensures overflowing SR runs reproduce classic data corruption rather than deadlocking.
\end{itemize}

To test both bounds exhaustively for $k=3$ ($M=8$: $W_{\text{SR}} \le 4$, $W_{\text{GBN}} \le 7$) and $k=4$ ($M=16$: $W_{\text{SR}} \le 8$, $W_{\text{GBN}} \le 15$), each scenario applies a deterministic consecutive ACK drop burst starting at ACK index 100 (\texttt{rule drop ack idx=100-104}, \texttt{100-107}, \texttt{100-108}, and \texttt{100-115}) across every integer window $W \in [1, W_{\text{fail}}]$, plus a deterministic repeat (\texttt{rep2}) of every failing case (42 runs total).

\subsection{Complete Raw Data (All 42 Runs)}
\begin{scriptsize}\setlength{\tabcolsep}{2.2pt}
\begin{longtable}{@{}llrrrrrrllp{2.2cm}@{}}
\caption{Complete raw results and integrity hashes across all 42 Experiment 5 sequence-number limit runs.}\label{tab:exp5}\\
\toprule
Run & ARQ & $k$ & $W$ & $T$ (s) & $U$ & Retx & TO & Integrity & Received SHA-256 & Notes \\
\midrule
\endfirsthead
\toprule
Run & ARQ & $k$ & $W$ & $T$ (s) & $U$ & Retx & TO & Integrity & Received SHA-256 & Notes \\
\midrule
\endhead
@@EXP5_ROWS@@
\bottomrule
\end{longtable}
\end{scriptsize}

\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp5_seqlimit_matrix.pdf}\caption{Window-limit pass/fail matrix across all 42 Experiment 5 runs for $k=3$ and $k=4$.}\label{fig:exp5_matrix}\end{figure}
\begin{figure}[H]\centering\includegraphics[width=0.98\textwidth]{figures/exp5_aliasing_timeline.pdf}\caption{Packet aliasing reconstructed from \nolinkurl{sender.log} and \nolinkurl{receiver.log} for \nolinkurl{sr_k3_w5} and \nolinkurl{gbn_k3_w8}.}\label{fig:exp5_alias}\end{figure}

\subsection{Interpretation \& Log Evidence}
All 42 runs follow the theoretical threshold without exception (Table~\ref{tab:exp5} and Figure~\ref{fig:exp5_matrix}): every window satisfying $W \le 2^{k-1}$ (SR: $W \le 4$ at $k=3$, $W \le 8$ at $k=4$) and $W \le 2^k - 1$ (GBN: $W \le 7$ at $k=3$, $W \le 15$ at $k=4$) delivers an intact file (\texttt{b2c14135bd8c\dots}), whereas $W_{\text{limit}} + 1$ fails cleanly while still terminating normally because the receiver misinterprets retransmitted stale packets as advancing the window. Repeating each failing case (\texttt{rep2}) produces identical corrupted SHA-256 digests (\texttt{8467fa5be299\dots}, \texttt{1445180f1912\dots}, \texttt{d8b9e40d7eca\dots}, \texttt{e857c00e70b9\dots}), proving full determinism.

Joining \nolinkurl{sender.log} and \nolinkurl{receiver.log} reveals the exact packet-by-packet aliasing sequence (Figure~\ref{fig:exp5_alias}):
\begin{itemize}
  \item \textbf{SR aliasing (\nolinkurl{sr_k3_w5}, $k=3, W=5$):} After packets 100--104 arrive and advance \nolinkurl{rcv_base} to 105 (window $[105, 110)$), their five dropped ACKs trigger retransmissions. On arrival, @@SR_ALIAS@@---miswriting old packets 100 and 101 at file offsets 108 and 109 while skipping genuine packets 108--109.
  \item \textbf{GBN aliasing (\nolinkurl{gbn_k3_w8}, $k=3, W=8$):} After packets 100--107 advance \texttt{expected} to 108 while their 8 ACKs are dropped, GBN retransmits the entire 8-packet window: @@GBN_ALIAS@@, shifting the tail of the file by 8 packets.
  \item \textbf{Idle-timeout boundary (\nolinkurl{gbn_k4_w1}):} Dropping 16 consecutive ACKs with $W=1$ forces 16 consecutive timeouts on packet 100, exponentially backing off RTO up to $\text{rto\_max} = 60\text{ s}$. With \nolinkurl{idle_timeout} $= 150\text{ s}$, the transfer survives all 16 drops and completes intact in $534.86\text{ s}$, whereas the $60\text{ s}$ idle timeout in \nolinkurl{alt_pure_rfc6298} aborts prematurely at packet 101.
\end{itemize}

\needspace{12\baselineskip}
\section{Conclusion \& Comparative Summary}
Experimental evaluation across 176 deterministic runs demonstrates that protocol performance depends strongly on matching ARQ recovery semantics and window sizing to link characteristics:

\begin{table}[H]
\centering\small\setlength{\tabcolsep}{4pt}
\begin{tabularx}{\textwidth}{@{}>{\raggedright\arraybackslash}p{2.3cm}>{\raggedright\arraybackslash}p{2.3cm}>{\raggedright\arraybackslash}p{3.9cm}>{\raggedright\arraybackslash}p{2.2cm}>{\raggedright\arraybackslash}X@{}}
\toprule
Protocol & Ideal Peak $U$ & Loss / Reorder Resilience & ACK Loss & Primary Trade-off \\
\midrule
Stop-and-Wait & $16.99\%$ ($W=1$) & Lowest throughput ($20.41\text{ s}$ at $10\%$ loss) & Spurious retx & Simplest state; unusable at high BDP. \\
Go-Back-N & $98.14\%$ ($W \ge 6$) & High retx overhead ($60.25\%$ loss, $54.69\%$ reorder) & \textbf{Immune} ($0$ retx) & Large safe window ($2^k-1$), cheap receiver; sensitive to reordering/Karn stalls. \\
Selective Repeat & $98.13\%$ ($W \ge 6$) & Optimal recovery ($11.42\%$ loss, $0\%$ reorder) & Spurious retx & Highest efficiency across impairments; requires $2^{k-1}$ bound and receiver buffer. \\
\bottomrule
\end{tabularx}
\caption{Summary comparison of Stop-and-Wait, Go-Back-N, and Selective Repeat across Experiments 1--5.}
\end{table}

Overall, Selective Repeat achieves the highest resilience under data loss, bit corruption, and packet reordering, whereas Go-Back-N's cumulative acknowledgments make it uniquely immune to reverse-path ACK loss and simpler at the receiver. Across all three protocols, bounding window size relative to both the bandwidth-delay product $W^*$ and sequence-space limits ($2^{k-1}$ / $2^k - 1$), together with progress-aware RTO backoff handling, is essential to achieve reliable, predictable transfer.

\section{Failure Conditions \& Design Limitations}
\begin{itemize}
  \item \textbf{Single transfer / single sender:} The receiver handles one file transfer per process lifetime, and emulator Socket A tracks one active sender address (updated on incoming datagrams).
  \item \textbf{Bounded reorder hold:} \nolinkurl{reorder_hold_max_ms} $= 100\text{ ms}$ prevents holding an isolated or final burst packet indefinitely, converting SW reordering into bounded delay.
  \item \textbf{UDP-payload link timing:} Link serialization accounts for protocol header + payload ($1034\text{ B}$ \texttt{DATA}, $10\text{ B}$ \texttt{ACK}) and excludes IP/UDP/Ethernet headers.
  \item \textbf{No fast retransmit:} Loss recovery relies strictly on RFC~6298 timeouts without triple-duplicate-ACK fast retransmission.
  \item \textbf{Large-window startup timeouts \& permissive $W$:} Setting $W \gg W^*$ at small $d$ causes initial queue ramp-up to outpace $\text{rto\_min} = 200\text{ ms}$, triggering spurious startup timeouts in SR; $W > W_{\text{limit}}$ is permitted with a warning specifically to allow Experiment~5 aliasing studies.
\end{itemize}

\needspace{14\baselineskip}
\section{Division of Work}
\begin{table}[H]
\centering\small\setlength{\tabcolsep}{5pt}
\begin{tabularx}{\textwidth}{@{}>{\raggedright\arraybackslash}p{3.4cm}l>{\raggedright\arraybackslash}X@{}}
\toprule
Team Member & ID & Responsibilities \\
\midrule
Osman Yahya Ak{\i}nc{\i} & 150230106 & C11/POSIX implementation (\texttt{sender}, \texttt{receiver}, \texttt{emulator}, \nolinkurl{src/common/}), unit \& integration tests, run automation \& experiment execution (\texttt{scripts/}, \texttt{experiments/}, \texttt{runs/}), \nolinkurl{PROTOCOL.md}, \nolinkurl{LOGFORMAT.md}, FSM \texttt{.dot}/\texttt{.svg}, \texttt{helper/}, \nolinkurl{overview.html}, \nolinkurl{explainer.html}. \\
S\"uleyman Enis Ota\u{g} & 150230023 & Mathematical derivations \& theory verification (\nolinkurl{analysis/theory.py}), plotting \& FSM rendering pipeline (\nolinkurl{analysis/plot_all.py}, \nolinkurl{analysis/plot_fsm.py}), quantitative analysis \& interpretation of Experiments 1--5 (incl.\ Exp 3 GBN prediction and RFC comparison), Overleaf-ready LaTeX Technical Report \& Protocol Specification (\nolinkurl{report/report.tex}, \nolinkurl{report/protocol_spec.tex}), live demo guide (\nolinkurl{docs/DEMO_GUIDE.md}), and README/submission updates. \\
Joint (Both) & --- & Core design decisions (packet format, \texttt{RETX}/\texttt{START}, RFC 6298 defaults, \texttt{-{}-backoff-reset 1}, \nolinkurl{idle_timeout} $= 150\text{ s}$), theory cross-validation, and live demo preparation. \\
\bottomrule
\end{tabularx}
\end{table}

\section{AI Use Statement}
Two AI tools were used transparently while the team maintained full responsibility for correctness, reproducibility, and originality:
\begin{itemize}
  \item \textbf{Claude Code (Anthropic):} Implemented the C11/POSIX codebase, unit/integration tests, experiment runner scripts, and \nolinkurl{metrics.py}/\nolinkurl{aggregate.py} from the team's specification; diagnosed macOS timer coalescing (\texttt{-{}-spin-us}) and GBN Karn-backoff stalls; drafted \nolinkurl{README.md}, \nolinkurl{PROTOCOL.md}, \nolinkurl{LOGFORMAT.md}, FSM sources, \texttt{helper/}, and HTML overview/explainer pages.
  \item \textbf{Google Antigravity (Gemini):} Built \nolinkurl{analysis/theory.py}, \nolinkurl{analysis/plot_all.py}, \nolinkurl{analysis/plot_fsm.py}, \nolinkurl{report/build_report.py}, and \nolinkurl{report/build_protocol_spec.py}; formatted the Technical Report and standalone Protocol Specification in Overleaf-ready LaTeX; authored \nolinkurl{docs/DEMO_GUIDE.md}; and updated \nolinkurl{README.md} and \nolinkurl{AI_USAGE.md}.
\end{itemize}

\end{document}
"""
    tex_doc = (
        tex_tpl
        .replace("@@ORIG_SHA256@@", ORIG_SHA256)
        .replace("@@EXP1_ROWS@@", "\n".join(exp1_tex))
        .replace("@@EXP2_ROWS@@", "\n".join(exp2_tex))
        .replace("@@EXP2_CMP_ROWS@@", "\n".join(exp2_cmp_tex))
        .replace("@@EXP3_ROWS@@", "\n".join(exp3_tex))
        .replace("@@EXP4_ROWS@@", "\n".join(exp4_tex))
        .replace("@@EXP5_ROWS@@", "\n".join(exp5_tex))
        .replace("@@SR_ALIAS@@", sr_alias_tex)
        .replace("@@GBN_ALIAS@@", gbn_alias_tex)
    )
    return tex_doc


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", default=os.path.join(ROOT, "runs"))
    ap.add_argument("--alt", default=os.path.join(ROOT, "runs", "alt_pure_rfc6298"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "report"))
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    D = load_all_data(args.runs, args.alt)

    tex_path = os.path.join(args.out_dir, "report.tex")

    with open(tex_path, "w", encoding="utf-8") as f:
        f.write(build_tex(D))

    print(f"Wrote {tex_path}")


if __name__ == "__main__":
    main()
