#!/usr/bin/env python3
"""Embed measured results into docs/overview.html (in place, standard library only).

usage: scripts/build_overview.py [RUNS_DIR]
Collects the summary.json of every run in RUNS_DIR/exp1..exp5 (and RUNS_DIR/alt_pure_rfc6298/*),
a few RTT/RTO traces and the Experiment 5 aliasing evidence, and writes them as one
`const DATA = {...};` line into docs/overview.html. Every number in the results section of the
page is rendered from that line, so re-running the experiments and this script updates the page.
"""
import csv
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "runs")
HTML = os.path.join(ROOT, "docs", "overview.html")
sys.path.insert(0, os.path.join(ROOT, "analysis"))
from metrics import parse_log  # noqa: E402


def r3(x):
    return None if x is None else round(x, 4)


def run_entry(d):
    with open(os.path.join(d, "summary.json")) as f:
        s = json.load(f)
    _, S = parse_log(os.path.join(d, "sender.log"))
    sum_rto = sum(int(e["i"]["rto_old"]) for e in S if e["event"] == "TIMEOUT" and e["type"] == "DATA") / 1e6
    return {
        "T": r3(s["completion_s"]), "U": r3(s["utilization"]), "gp": r3(s["goodput_bps"]),
        "ovh": r3(s["retx_overhead"]), "sends": s["data_sends"], "retx": s["data_retx"], "to": s["timeouts"],
        "spur": s["retx_already_received"], "spi": s["retx_prev_copy_intact"], "rtt": r3(s["rtt_mean_ms"]), "rttmin": r3(s["rtt_min_ms"]),
        "rttmax": r3(s["rtt_max_ms"]), "ok": s["integrity"], "late": r3(s["emu_late_us_mean"]),
        "ackc": s["ack_corrupt_detected"], "rcvc": s["rcv_corrupt_detected"], "dup": s["rcv_recv_dup"],
        "disc": s["rcv_discard"], "drops": s["emu_drops"], "sumrto": round(sum_rto, 3),
        "fail": s["sender_fail_reason"], "sha": (s["sha256_received"] or "")[:16],
        "edup": s["emu_dup"], "ecor": s["emu_corrupt"], "ehold": s["emu_hold"],
    }


def trace(d, max_pts=600):
    p = os.path.join(d, "rtt.csv")
    if not os.path.exists(p):
        return None
    pts, to = [], []
    with open(p) as f:
        for r in csv.DictReader(f):
            t = round(float(r["t_ms"]), 1)
            if r["event"] == "RTT":
                pts.append([t, float(r["rtt_ms"]), round(float(r["srtt_ms"]), 2), float(r["rto_ms"])])
            else:
                pts.append([t, None, None, float(r["rto_ms"])])
                to.append(t)
    if len(pts) > max_pts:
        step = len(pts) / max_pts
        pts = [pts[int(i * step)] for i in range(max_pts)]
    return {"pts": pts, "to": to}


def aliasing(d):
    """Sender retransmissions that the receiver accepted as a different (new) packet."""
    _, S = parse_log(os.path.join(d, "sender.log"))
    _, R = parse_log(os.path.join(d, "receiver.log"))
    rx = [e for e in R if e["event"] in ("RECV_NEW", "RECV_DUP", "DISCARD")]
    out = []
    j = 0
    for e in S:
        if e["event"] != "RETX":
            continue
        a, s, t = int(e["abs"]), e["seq"], e["t"]
        while j < len(rx) and rx[j]["t"] < t:
            j += 1
        for x in rx[j:]:
            if x["seq"] == s:
                out.append({"retx": a, "seq": int(s), "rx": x["event"],
                            "as": int(x["abs"]) if x["abs"] else None})
                break
    return out


def main():
    D = {"runs": {}, "rtt": {}, "alias": {}}
    for d in sorted(glob.glob(os.path.join(RUNS, "exp*", "*"))) + \
            sorted(glob.glob(os.path.join(RUNS, "alt_pure_rfc6298", "exp*", "*"))):
        if not os.path.exists(os.path.join(d, "summary.json")):
            continue
        key = os.path.relpath(d, RUNS).replace("alt_pure_rfc6298/", "alt/")
        D["runs"][key] = run_entry(d)
    for key in ("exp1/sr_w32", "exp3/sw_d200_s1", "exp3/sr_w64_d20_s1", "exp2/gbn_loss0.10_s1",
                "alt/exp2/gbn_loss0.10_s1"):
        t = trace(os.path.join(RUNS, key.replace("alt/", "alt_pure_rfc6298/")))
        if t:
            D["rtt"][key] = t
    for key in ("exp5/sr_k3_w5", "exp5/sr_k3_w4", "exp5/gbn_k3_w8", "exp5/gbn_k3_w7"):
        p = os.path.join(RUNS, key)
        if os.path.exists(os.path.join(p, "sender.log")):
            D["alias"][key] = aliasing(p)
    js = "const DATA = " + json.dumps(D, separators=(",", ":"), allow_nan=False) + ";"
    with open(HTML) as f:
        html = f.read()
    html, n = re.subn(r"^(const DATA = .*;|/\*__DATA__\*/)$", lambda m: js, html, count=1, flags=re.M)
    if n != 1:
        sys.exit("build_overview: DATA line not found")
    with open(HTML, "w") as f:
        f.write(html)
    print(f"{HTML}: {len(D['runs'])} runs, {len(D['rtt'])} traces")


if __name__ == "__main__":
    main()
