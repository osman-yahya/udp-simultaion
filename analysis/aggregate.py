#!/usr/bin/env python3
"""Combine the summary.json files of one experiment into a single CSV.

usage: analysis/aggregate.py runs/expN [--recompute]

Writes runs/expN/expN_summary.csv with one row per run directory (sorted by name).
--recompute re-runs metrics.py on every run first (e.g. after changing a metric definition).
"""
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics  # noqa: E402

COLS = [
    "run", "arq", "window", "k", "payload", "seed",
    "rate_fwd_bps", "delay_fwd_ms", "jitter_fwd_ms", "loss_data", "loss_ack",
    "corrupt", "duplicate", "reorder", "rules",
    "completion_s", "goodput_bps", "utilization", "retx_overhead",
    "data_sends", "data_retx", "timeouts", "retx_already_received", "retx_prev_copy_intact",
    "rtt_samples", "rtt_min_ms", "rtt_mean_ms", "rtt_max_ms", "rto_final_ms",
    "ack_ignored", "ack_corrupt_detected", "rcv_corrupt_detected", "rcv_recv_dup", "rcv_discard",
    "emu_drops", "emu_corrupt_fwd", "emu_corrupt_rev", "emu_dup_fwd", "emu_dup_rev",
    "emu_hold_fwd", "emu_hold_rev",
    "sender_done", "sender_fail_reason", "integrity", "sha256_received",
]


def flatten(name, s):
    sc = s.get("scenario", {})
    row = {"run": name}
    for k in COLS:
        if k in s:
            row[k] = s[k]
    row["seed"] = sc.get("seed")
    for k in ("rate_fwd_bps", "delay_fwd_ms", "jitter_fwd_ms", "loss_data", "loss_ack",
              "corrupt", "duplicate", "reorder"):
        row[k] = sc.get(k)
    row["rules"] = " | ".join(s.get("rules", []))
    for ev in ("corrupt", "dup", "hold"):
        for d in ("fwd", "rev"):
            row[f"emu_{ev}_{d}"] = s.get(f"emu_{ev}", {}).get(d, 0)
    row["emu_drops"] = ";".join(f"{k}={v}" for k, v in sorted(s.get("emu_drops", {}).items()))
    return row


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    exp_dir = sys.argv[1].rstrip("/")
    rows = []
    for name in sorted(os.listdir(exp_dir)):
        d = os.path.join(exp_dir, name)
        if not os.path.isdir(d):
            continue
        p = os.path.join(d, "summary.json")
        if "--recompute" in sys.argv or not os.path.exists(p):
            if not os.path.exists(os.path.join(d, "sender.log")):
                continue
            out = metrics.compute(d)
            with open(p, "w") as f:
                json.dump(out, f, indent=2)
        with open(p) as f:
            rows.append(flatten(name, json.load(f)))
    out = os.path.join(exp_dir, os.path.basename(exp_dir) + "_summary.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"{out}: {len(rows)} runs")


if __name__ == "__main__":
    main()
