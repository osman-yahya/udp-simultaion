#!/usr/bin/env python3
"""Theoretical models and verification against measured BLG 337E experiment CSVs.

Usage:
    python analysis/theory.py [--runs runs] [--json]
"""
import argparse
import csv
import json
import math
import os
import sys

# Baseline configuration (docs/assignment.pdf §3.1 & docs/PROTOCOL.md)
FILE_BYTES = 262144
PAYLOAD = 1024
HEADER = 10
DATA_BYTES = HEADER + PAYLOAD  # 1034 B
ACK_BYTES = HEADER             # 10 B
N_PKTS = math.ceil(FILE_BYTES / PAYLOAD)  # 256
RATE_BPS = 1_000_000

T_DATA_MS = (DATA_BYTES * 8.0) / RATE_BPS * 1000.0  # 8.272 ms
T_ACK_MS = (ACK_BYTES * 8.0) / RATE_BPS * 1000.0    # 0.080 ms


def rtt0_ms(d_ms=20.0):
    """Zero-queue round-trip time (ms) for one DATA + one ACK at one-way delay d_ms."""
    return T_DATA_MS + 2.0 * d_ms + T_ACK_MS


def bdp_packets(d_ms=20.0):
    """Bandwidth-delay product in DATA packets: ceil(RTT0 / (L/R))."""
    return math.ceil(rtt0_ms(d_ms) / T_DATA_MS)


def ideal_model(W, d_ms=20.0, N=N_PKTS):
    """Ideal-network model for pipelined window W and one-way delay d_ms.

    Returns dict with T_s, goodput_bps, utilization, steady_rtt_ms, regime, W_star.
    """
    r0 = rtt0_ms(d_ms)
    w_star = bdp_packets(d_ms)
    if W * T_DATA_MS < r0:
        regime = "window-limited"
        rounds = math.ceil(N / W)
        rem = N - (rounds - 1) * W
        t_ms = (rounds - 1) * r0 + (rem - 1) * T_DATA_MS + r0
    else:
        regime = "link-limited"
        t_ms = (N - 1) * T_DATA_MS + r0
    t_s = t_ms / 1000.0
    u = (N * T_DATA_MS) / t_ms
    gp = (FILE_BYTES * 8.0) / t_s
    steady_rtt = max(r0, W * T_DATA_MS)
    return {
        "W": W,
        "d_ms": d_ms,
        "rtt0_ms": r0,
        "W_star": w_star,
        "regime": regime,
        "T_s": t_s,
        "utilization": u,
        "goodput_bps": gp,
        "steady_rtt_ms": steady_rtt,
    }


def loss_model(p, W=16, N=N_PKTS, rto_ms=200.0):
    """Packet-loss theoretical metrics for independent loss probability p.

    Returns dict with expected_losses, sr_overhead, gbn_overhead_approx,
    sw_expected_T_s, sr_expected_T_s.
    """
    if p <= 0.0:
        return {
            "p": 0.0,
            "expected_losses": 0.0,
            "sr_overhead": 0.0,
            "gbn_overhead_approx": 0.0,
            "sw_expected_T_s": (N * rtt0_ms(20.0)) / 1000.0,
            "sr_expected_T_s": ideal_model(W, 20.0, N)["T_s"],
        }
    e_loss = N * p / (1.0 - p)
    sr_ovh = p
    # Approximate GBN retransmission overhead when each loss causes a timeout
    # after ~1 window and resends W packets (neglecting consecutive-window clustering).
    gbn_ovh = (W * p) / (1.0 - p + W * p)
    sw_t_s = (N * rtt0_ms(20.0) + e_loss * rto_ms) / 1000.0
    sr_t_s = ideal_model(W, 20.0, N)["T_s"] + e_loss * (rto_ms / 1000.0) * 0.5
    return {
        "p": p,
        "expected_losses": e_loss,
        "sr_overhead": sr_ovh,
        "gbn_overhead_approx": gbn_ovh,
        "sw_expected_T_s": sw_t_s,
        "sr_expected_T_s": sr_t_s,
    }


def sw_realised_T_s(sum_rto_s, d_ms=20.0, N=N_PKTS):
    """Stop-and-Wait realised completion time: N * RTT0 + sum(RTO at timeouts)."""
    return (N * rtt0_ms(d_ms)) / 1000.0 + sum_rto_s


def seqlimit(arq, k):
    """Maximum safe window size for ARQ ('gbn' or 'sr') and sequence width k."""
    m = 1 << k
    if arq == "gbn":
        return m - 1
    if arq == "sr":
        return 1 << (k - 1)
    if arq == "sw":
        return 1
    raise ValueError(f"Unknown ARQ: {arq}")


def _load_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def verify_runs(runs_dir="runs"):
    """Verify theoretical predictions against measured summary CSVs."""
    report = {"constants": {
        "file_bytes": FILE_BYTES,
        "n_pkts": N_PKTS,
        "t_data_ms": T_DATA_MS,
        "t_ack_ms": T_ACK_MS,
        "rtt0_baseline_ms": rtt0_ms(20.0),
        "bdp_baseline_pkts": bdp_packets(20.0),
    }}

    # Exp 1 verification
    exp1_rows = _load_csv(os.path.join(runs_dir, "exp1", "exp1_summary.csv"))
    exp1_checks = []
    for r in exp1_rows:
        arq = r["arq"]
        W = int(r["window"])
        t_meas = float(r["completion_s"])
        u_meas = float(r["utilization"])
        m = ideal_model(W, 20.0)
        rel_err_pct = (t_meas - m["T_s"]) / m["T_s"] * 100.0
        exp1_checks.append({
            "run": r["run"],
            "arq": arq,
            "W": W,
            "T_meas_s": round(t_meas, 4),
            "T_theory_s": round(m["T_s"], 4),
            "rel_err_pct": round(rel_err_pct, 2),
            "U_meas": round(u_meas, 4),
            "U_theory": round(m["utilization"], 4),
            "retx": int(r["data_retx"]),
        })
    report["exp1"] = sorted(exp1_checks, key=lambda x: (x["arq"], x["W"]))

    # Exp 3 verification
    exp3_rows = _load_csv(os.path.join(runs_dir, "exp3", "exp3_summary.csv"))
    exp3_checks = []
    for r in exp3_rows:
        arq = r["arq"]
        W = int(r["window"])
        d = float(r["delay_fwd_ms"])
        t_meas = float(r["completion_s"])
        u_meas = float(r["utilization"])
        m = ideal_model(W, d)
        rel_err_pct = (t_meas - m["T_s"]) / m["T_s"] * 100.0
        exp3_checks.append({
            "run": r["run"],
            "arq": arq,
            "W": W,
            "d_ms": d,
            "W_star": m["W_star"],
            "T_meas_s": round(t_meas, 4),
            "T_theory_s": round(m["T_s"], 4),
            "rel_err_pct": round(rel_err_pct, 2),
            "U_meas": round(u_meas, 4),
            "U_theory": round(m["utilization"], 4),
            "retx": int(r["data_retx"]),
        })
    report["exp3"] = sorted(exp3_checks, key=lambda x: (x["arq"], x["W"], x["d_ms"]))

    # Exp 5 verification
    exp5_rows = _load_csv(os.path.join(runs_dir, "exp5", "exp5_summary.csv"))
    exp5_mismatches = []
    for r in exp5_rows:
        arq = r["arq"]
        k = int(r["k"])
        W = int(r["window"])
        ok = r["integrity"] == "True"
        expected_ok = W <= seqlimit(arq, k)
        if ok != expected_ok:
            exp5_mismatches.append(r["run"])
    report["exp5"] = {
        "total_runs": len(exp5_rows),
        "boundary_mismatches": exp5_mismatches,
        "all_match_theory": len(exp5_mismatches) == 0,
    }
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    res = verify_runs(args.runs)
    if args.json:
        print(json.dumps(res, indent=2))
        return

    c = res["constants"]
    print(f"Baseline: T_DATA={c['t_data_ms']:.3f} ms, T_ACK={c['t_ack_ms']:.3f} ms, "
          f"RTT0={c['rtt0_baseline_ms']:.3f} ms, W*={c['bdp_baseline_pkts']}")
    print("\n=== Experiment 1: Theory vs Measured ===")
    print(f"{'Run':12s} {'W':>3s} {'T_meas':>8s} {'T_theo':>8s} {'Err%':>7s} {'U_meas':>7s} {'U_theo':>7s} {'Retx':>5s}")
    for x in res["exp1"]:
        print(f"{x['run']:12s} {x['W']:3d} {x['T_meas_s']:8.4f} {x['T_theory_s']:8.4f} "
              f"{x['rel_err_pct']:+7.2f} {x['U_meas']:7.4f} {x['U_theory']:7.4f} {x['retx']:5d}")

    print("\n=== Experiment 3: Theory vs Measured ===")
    print(f"{'Run':16s} {'W':>3s} {'d':>4s} {'W*':>3s} {'T_meas':>8s} {'T_theo':>8s} {'Err%':>7s} {'U_meas':>7s} {'U_theo':>7s} {'Retx':>5s}")
    for x in res["exp3"]:
        print(f"{x['run']:16s} {x['W']:3d} {x['d_ms']:4.0f} {x['W_star']:3d} {x['T_meas_s']:8.4f} {x['T_theory_s']:8.4f} "
              f"{x['rel_err_pct']:+7.2f} {x['U_meas']:7.4f} {x['U_theory']:7.4f} {x['retx']:5d}")

    e5 = res["exp5"]
    print(f"\n=== Experiment 5: {e5['total_runs']} runs, boundary mismatches: {e5['boundary_mismatches']} ===")
    if not e5["all_match_theory"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
