#!/usr/bin/env python3
"""Embed experiment results into docs/explainer.html (in place, standard library only).

usage: scripts/build_explainer.py [RUNS_DIR]
Replaces the single line starting with `const DATA =` in docs/explainer.html with the numbers
and RTT/RTO traces taken from runs/exp1..exp5. Re-run after re-running the experiments.
"""
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "runs")
HTML = os.path.join(ROOT, "docs", "explainer.html")


def summ(exp, name):
    p = os.path.join(RUNS, exp, name, "summary.json")
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


def trace(exp, name, label, note, max_pts=700):
    p = os.path.join(RUNS, exp, name, "rtt.csv")
    if not os.path.exists(p):
        return None
    pts, to = [], []
    with open(p) as f:
        for r in csv.DictReader(f):
            t = float(r["t_ms"])
            if r["event"] == "RTT":
                pts.append([round(t, 1), float(r["rtt_ms"]), round(float(r["srtt_ms"]), 2), float(r["rto_ms"])])
            else:
                pts.append([round(t, 1), None, None, float(r["rto_ms"])])
                to.append(round(t, 1))
    if len(pts) > max_pts:
        step = len(pts) / max_pts
        pts = [pts[int(i * step)] for i in range(max_pts)]
    return {"label": label, "note": note, "pts": pts, "to": to}


def main():
    D = {}
    e1 = {}
    for a, ws in (("sw", [1]), ("gbn", [1, 2, 4, 8, 16, 32]), ("sr", [1, 2, 4, 8, 16, 32])):
        for w in ws:
            s = summ("exp1", f"{a}_w{w}")
            if s and s["completion_s"]:
                e1[f"{a}_{w}"] = round(s["completion_s"], 3)
    D["exp1"] = e1
    e2 = {}
    for a in ("sw", "gbn", "sr"):
        for l in ("0", "0.05", "0.10"):
            s = summ("exp2", f"{a}_loss{l}_s1")
            if s and s["goodput_bps"]:
                e2[f"{a}_{l}"] = round(s["goodput_bps"] / 1e3, 1)
    D["exp2"] = e2
    e3 = {}
    for d in (20, 50, 100, 200):
        for key, name in (("sw", f"sw_d{d}_s1"), ("sr16", f"sr_w16_d{d}_s1"), ("sr64", f"sr_w64_d{d}_s1")):
            s = summ("exp3", name)
            if s and s["utilization"] is not None:
                e3[f"{key}_{d}"] = round(s["utilization"] * 100, 1)
    D["exp3"] = e3
    e4 = []
    for imp in ("corrupt", "reorder", "duplicate", "loss_ack"):
        for a in ("sw", "gbn", "sr"):
            s = summ("exp4", f"{a}_{imp}_s1")
            if s:
                e4.append({"imp": imp.replace("_", " "), "arq": a, "t": s["completion_s"] or 0,
                           "retx": s["data_retx"], "ok": s["integrity"]})
    D["exp4"] = e4
    e5 = []
    for a, k, wf in (("sr", 3, 5), ("gbn", 3, 8), ("sr", 4, 9), ("gbn", 4, 16)):
        oks, allok = [], True
        for w in range(1, wf):
            s = summ("exp5", f"{a}_k{k}_w{w}")
            if s and s["integrity"]:
                oks.append(w)
            else:
                allok = False
        f1, f2 = summ("exp5", f"{a}_k{k}_w{wf}"), summ("exp5", f"{a}_k{k}_w{wf}_rep2")
        e5.append({"arq": a, "k": k, "limit": wf - 1, "ok": oks, "fail": wf, "allok": allok,
                   "failed": bool(f1 and not f1["integrity"] and f1["sender_done"]),
                   "det": bool(f1 and f2 and f1["sha256_received"] == f2["sha256_received"])})
    D["exp5"] = e5
    n_runs, intact = 0, 0
    for e in ("exp1", "exp2", "exp3", "exp4", "exp5"):
        d = os.path.join(RUNS, e)
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            s = summ(e, name)
            if s:
                n_runs += 1
                if e != "exp5" and s["integrity"]:
                    intact += 1
    exp14 = sum(len([n for n in os.listdir(os.path.join(RUNS, e)) if summ(e, n)])
                for e in ("exp1", "exp2", "exp3", "exp4") if os.path.isdir(os.path.join(RUNS, e)))
    D["headline"] = {"runs": n_runs, "intact": f"{intact}/{exp14}"}
    D["rtt"] = {}
    for key, args in {
        "sw200": ("exp3", "sw_d200_s1", "SW · 200 ms ± 20 ms",
                  "Stop-and-Wait over a 200 ms (±20 ms jitter) path: RTT ≈ 408 ms. The RTO settles at SRTT + 4·RTTVAR, "
                  "a little above the jittery samples."),
        "sr64": ("exp3", "sr_w64_d100_s1", "SR W=64 · 100 ms",
                 "SR with W = 64 at 100 ms: the RTT climbs as the window fills the emulator queue; RTTVAR keeps the RTO above it."),
        "sr32": ("exp1", "sr_w32", "SR W=32 · ideal",
                 "Ideal network, SR W = 32: the first window's RTT ramps from 48 ms to ≈ 265 ms through queueing faster than "
                 "SRTT follows, so a few packets time out spuriously (red lines) early in the transfer."),
        "gbn10": ("alt_pure_rfc6298/exp2", "gbn_loss0.10_s1", "GBN · 10 % loss (pure RFC 6298)",
                  "GBN, 10 % loss, pure RFC 6298 + Karn: after a timeout every outstanding packet is a retransmission, so no valid "
                  "sample arrives and the backoff doubles up to the 60 s ceiling. Our default (--backoff-reset 1) avoids this."),
    }.items():
        t = trace(*args)
        if t:
            D["rtt"][key] = t
    js = "const DATA = " + json.dumps(D, separators=(",", ":"), allow_nan=False) + ";"
    with open(HTML) as f:
        html = f.read()
    html, n = re.subn(r"^const DATA = .*;$", lambda m: js, html, count=1, flags=re.M)
    if n != 1:
        sys.exit("build_explainer: no `const DATA =` line found")
    with open(HTML, "w") as f:
        f.write(html)
    print(f"{HTML}: embedded {n_runs} runs, {len(D['rtt'])} RTT traces")


if __name__ == "__main__":
    main()
