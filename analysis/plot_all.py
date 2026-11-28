#!/usr/bin/env python3
"""Generate publication-quality plots (PNG + PDF) for BLG 337E Project 1 from logs/CSVs.

Usage:
    python analysis/plot_all.py [--runs runs] [--alt runs/alt_pure_rfc6298] [--out report/figures]
"""
import argparse
import csv
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from PIL import Image, ImageChops

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, THIS_DIR)
import metrics  # noqa: E402
import plot_fsm  # noqa: E402
import theory   # noqa: E402

# Okabe-Ito colorblind-safe palette
C_SW = "#D55E00"
C_GBN = "#0072B2"
C_SR = "#009E73"
C_THEORY = "#222222"
C_TIMEOUT = "#C0392B"
C_ALT = "#CC79A7"
C_AMBER = "#E69F00"
C_MUTED = "#6C7A89"

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#CCCCCC",
    "axes.linewidth": 0.9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 8.5,
    "legend.framealpha": 0.92,
    "legend.edgecolor": "#DDDDDD",
    "grid.color": "#E0E0E0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.7,
    "font.family": "DejaVu Sans",
})


def load_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_rtt_csv(path):
    times, rtts, srtts, rtos, to_times, to_rtos = [], [], [], [], [], []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            t_s = float(r["t_ms"]) / 1000.0
            rto = float(r["rto_ms"])
            if r["event"] == "RTT":
                times.append(t_s)
                rtts.append(float(r["rtt_ms"]))
                srtts.append(float(r["srtt_ms"]))
                rtos.append(rto)
            else:
                to_times.append(t_s)
                to_rtos.append(rto)
    return {
        "t": np.array(times),
        "rtt": np.array(rtts),
        "srtt": np.array(srtts),
        "rto": np.array(rtos),
        "to_t": np.array(to_times),
        "to_rto": np.array(to_rtos),
    }


def save_fig(fig, out_dir, name):
    os.makedirs(out_dir, exist_ok=True)
    png_path = os.path.join(out_dir, f"{name}.png")
    pdf_path = os.path.join(out_dir, f"{name}.pdf")
    fig.savefig(png_path, dpi=300, bbox_inches="tight", pad_inches=0.12)
    fig.savefig(pdf_path, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    print(f"  wrote {name}.png & {name}.pdf")


# ---------------------------------------------------------------------- Exp 1
def plot_exp1(runs_dir, out_dir):
    rows = load_csv(os.path.join(runs_dir, "exp1", "exp1_summary.csv"))
    by_arq = {"sw": [], "gbn": [], "sr": []}
    for r in rows:
        by_arq[r["arq"]].append(r)
    for k in by_arq:
        by_arq[k].sort(key=lambda r: int(r["window"]))

    ws_grid = [1, 2, 4, 8, 16, 32]
    w_cont = np.unique(np.concatenate([np.arange(1, 33, 1), np.array([5, 6, 7])]))
    t_theo = [theory.ideal_model(int(w))["T_s"] for w in w_cont]
    gp_theo = [theory.ideal_model(int(w))["goodput_bps"] / 1e3 for w in w_cont]
    u_theo = [theory.ideal_model(int(w))["utilization"] * 100.0 for w in w_cont]
    rtt_theo = [theory.ideal_model(int(w))["steady_rtt_ms"] for w in w_cont]

    # Figure 1: Completion Time & Goodput vs W
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3), constrained_layout=True)

    ax1.plot(w_cont, t_theo, "--", color=C_THEORY, lw=1.6, label="Theory $T(W)$")
    for arq, lbl, col, mk in [("gbn", "Go-Back-N", C_GBN, "o"),
                              ("sr", "Selective Repeat", C_SR, "s"),
                              ("sw", "Stop-and-Wait (W=1)", C_SW, "^")]:
        xs = [int(r["window"]) for r in by_arq[arq]]
        ys = [float(r["completion_s"]) for r in by_arq[arq]]
        ax1.plot(xs, ys, marker=mk, color=col, lw=1.8, ms=6.5, label=lbl, zorder=4 if arq == "sw" else 3)
    ax1.axvline(6, color=C_MUTED, ls=":", lw=1.2)
    ax1.text(6.35, 8.2, r"$W^* = 6$ (BDP)", fontsize=8.5, color=C_MUTED)
    sr32 = [r for r in by_arq["sr"] if int(r["window"]) == 32][0]
    ax1.annotate("SR W=32:\n25 spurious TOs", xy=(32, float(sr32["completion_s"])),
                 xytext=(15.5, 4.4), fontsize=8, color=C_TIMEOUT,
                 arrowprops=dict(arrowstyle="->", color=C_TIMEOUT, lw=1.0))
    ax1.set_xscale("log", base=2)
    ax1.set_xticks(ws_grid)
    ax1.set_xticklabels([str(w) for w in ws_grid])
    ax1.set_xlabel("Window size $W$ (packets)")
    ax1.set_ylabel("Completion time (s)")
    ax1.set_title("(a) Completion Time vs. Window Size")
    ax1.grid(True)
    ax1.legend(loc="upper right")

    ax2.plot(w_cont, gp_theo, "--", color=C_THEORY, lw=1.6, label="Theory")
    for arq, lbl, col, mk in [("gbn", "Go-Back-N", C_GBN, "o"),
                              ("sr", "Selective Repeat", C_SR, "s"),
                              ("sw", "Stop-and-Wait (W=1)", C_SW, "^")]:
        xs = [int(r["window"]) for r in by_arq[arq]]
        ys = [float(r["goodput_bps"]) / 1e3 for r in by_arq[arq]]
        ax2.plot(xs, ys, marker=mk, color=col, lw=1.8, ms=6.5, label=lbl, zorder=4 if arq == "sw" else 3)
    ax2.axvline(6, color=C_MUTED, ls=":", lw=1.2)
    ax2.text(6.3, 210, r"$W^* = 6$", fontsize=8.5, color=C_MUTED)
    ax2.annotate(f"SR W=32: {float(sr32['goodput_bps'])/1e3:.0f} kbit/s",
                 xy=(32, float(sr32["goodput_bps"]) / 1e3), xytext=(12, 740),
                 fontsize=8, color=C_TIMEOUT,
                 arrowprops=dict(arrowstyle="->", color=C_TIMEOUT, lw=1.0))
    ax2.set_xscale("log", base=2)
    ax2.set_xticks(ws_grid)
    ax2.set_xticklabels([str(w) for w in ws_grid])
    ax2.set_ylim(0, 1080)
    ax2.set_xlabel("Window size $W$ (packets)")
    ax2.set_ylabel("Goodput (kbit/s)")
    ax2.set_title("(b) Goodput vs. Window Size")
    ax2.grid(True)
    ax2.legend(loc="lower right")
    save_fig(fig, out_dir, "exp1_window_perf")

    # Figure 2: Utilization & Mean RTT vs W (Little's Law)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3), constrained_layout=True)
    ax1.plot(w_cont, u_theo, "--", color=C_THEORY, lw=1.6, label="Theory $U(W)$")
    for arq, lbl, col, mk in [("gbn", "Go-Back-N", C_GBN, "o"),
                              ("sr", "Selective Repeat", C_SR, "s"),
                              ("sw", "Stop-and-Wait (W=1)", C_SW, "^")]:
        xs = [int(r["window"]) for r in by_arq[arq]]
        ys = [float(r["utilization"]) * 100.0 for r in by_arq[arq]]
        ax1.plot(xs, ys, marker=mk, color=col, lw=1.8, ms=6.5, label=lbl)
    ax1.axvline(6, color=C_MUTED, ls=":", lw=1.2)
    ax1.text(6.35, 42, r"$W^* = 6$" + "\n(98.1% ceiling)", fontsize=8.5, color=C_MUTED)
    ax1.set_xscale("log", base=2)
    ax1.set_xticks(ws_grid)
    ax1.set_xticklabels([str(w) for w in ws_grid])
    ax1.set_ylim(0, 108)
    ax1.set_xlabel("Window size $W$ (packets)")
    ax1.set_ylabel("Link utilization (%)")
    ax1.set_title("(a) Link Utilization vs. Window Size")
    ax1.grid(True)
    ax1.legend(loc="lower right")

    ax2.plot(w_cont, rtt_theo, "--", color=C_THEORY, lw=1.6,
             label=r"Steady-state $\max(\mathrm{RTT}_0, W \cdot L/R)$")
    for arq, lbl, col, mk in [("gbn", "Go-Back-N (measured mean)", C_GBN, "o"),
                              ("sr", "Selective Repeat (measured mean)", C_SR, "s"),
                              ("sw", "Stop-and-Wait", C_SW, "^")]:
        xs = [int(r["window"]) for r in by_arq[arq]]
        ys = [float(r["rtt_mean_ms"]) for r in by_arq[arq]]
        ax2.plot(xs, ys, marker=mk, color=col, lw=1.8, ms=6.5, label=lbl)
    ax2.axvline(6, color=C_MUTED, ls=":", lw=1.2)
    ax2.text(6.4, 225, "Queueing regime\n($W > W^*$)", fontsize=8.5, color=C_MUTED)
    ax2.set_xscale("log", base=2)
    ax2.set_xticks(ws_grid)
    ax2.set_xticklabels([str(w) for w in ws_grid])
    ax2.set_xlabel("Window size $W$ (packets)")
    ax2.set_ylabel("Mean RTT (ms)")
    ax2.set_title("(b) Queueing Delay Growth (Little's Law)")
    ax2.grid(True)
    ax2.legend(loc="upper left")
    save_fig(fig, out_dir, "exp1_utilization_rtt")

    # Figure 3: SR W=32 RTT/SRTT/RTO trace
    tr = load_rtt_csv(os.path.join(runs_dir, "exp1", "sr_w32", "rtt.csv"))
    fig, ax = plt.subplots(figsize=(9.5, 4.0), constrained_layout=True)
    ax.plot(tr["t"], tr["rtt"], "o", color=C_GBN, ms=3.0, alpha=0.65, label="RTT sample")
    ax.plot(tr["t"], tr["srtt"], "-", color=C_SR, lw=1.8, label="SRTT")
    ax.step(tr["t"], tr["rto"], where="post", color=C_AMBER, lw=1.8, label="RTO (clamped ≥ 200 ms)")
    if len(tr["to_t"]):
        for idx, tt in enumerate(tr["to_t"]):
            ax.axvline(tt, color=C_TIMEOUT, alpha=0.28, lw=0.9,
                       label="Spurious timeout (25 total)" if idx == 0 else None)
    ax.axhline(200, color=C_MUTED, ls=":", lw=1.0, label="rto_min = 200 ms")
    ax.set_xlabel("Elapsed transfer time (s)")
    ax.set_ylabel("Milliseconds (ms)")
    ax.set_title("Experiment 1 — Selective Repeat ($W=32$, Ideal Network): First-Window Queue Ramp-Up & Spurious Timeouts")
    ax.grid(True)
    ax.legend(loc="upper right", ncol=2)
    save_fig(fig, out_dir, "exp1_sr_w32_rto")


# ---------------------------------------------------------------------- Exp 2
def plot_exp2(runs_dir, alt_dir, out_dir):
    rows = load_csv(os.path.join(runs_dir, "exp2", "exp2_summary.csv"))
    alt_rows = load_csv(os.path.join(alt_dir, "exp2", "exp2_summary.csv"))

    def group_loss(rs):
        d = {"sw": [], "gbn": [], "sr": []}
        for r in rs:
            d[r["arq"]].append(r)
        for k in d:
            d[k].sort(key=lambda r: float(r["loss_data"]))
        return d

    d_def = group_loss(rows)
    d_alt = group_loss(alt_rows)

    # Figure 4: Goodput & Completion Time vs Loss
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3), constrained_layout=True)
    for arq, lbl, col, mk in [("sr", "Selective Repeat (W=16)", C_SR, "s"),
                              ("gbn", "Go-Back-N (W=16, default)", C_GBN, "o"),
                              ("sw", "Stop-and-Wait", C_SW, "^")]:
        xs = [float(r["loss_data"]) * 100.0 for r in d_def[arq]]
        gps = [float(r["goodput_bps"]) / 1e3 for r in d_def[arq]]
        ts = [float(r["completion_s"]) for r in d_def[arq]]
        ax1.plot(xs, gps, marker=mk, color=col, lw=1.9, ms=6.5, label=lbl)
        ax2.plot(xs, ts, marker=mk, color=col, lw=1.9, ms=6.5, label=lbl)

    xs_alt = [float(r["loss_data"]) * 100.0 for r in d_alt["gbn"]]
    gps_alt = [float(r["goodput_bps"]) / 1e3 for r in d_alt["gbn"]]
    ax1.plot(xs_alt, gps_alt, marker="d", ls="--", color=C_ALT, lw=1.6, ms=6.0,
             label="GBN (pure RFC 6298)")

    ax1.set_xticks([0, 5, 10])
    ax1.set_xlabel("Data packet loss probability (%)")
    ax1.set_ylabel("Goodput (kbit/s)")
    ax1.set_title("(a) Goodput vs. Data Packet Loss")
    ax1.grid(True)
    ax1.legend(loc="upper right")

    ax2.set_xticks([0, 5, 10])
    ax2.set_xlabel("Data packet loss probability (%)")
    ax2.set_ylabel("Completion time (s)")
    ax2.set_title("(b) Completion Time (Default Timer)")
    ax2.grid(True)
    ax2.legend(loc="upper left")
    save_fig(fig, out_dir, "exp2_loss_perf")

    # Figure 5: Retransmission Overhead & Utilization vs Loss
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3), constrained_layout=True)
    p_grid = np.linspace(0, 0.105, 50)
    ax1.plot(p_grid * 100.0, p_grid * 100.0, "--", color=C_THEORY, lw=1.4, label=r"Theory SR ($p$)")
    gbn_ovh_theo = (16 * p_grid) / (1 - p_grid + 16 * p_grid) * 100.0
    ax1.plot(p_grid * 100.0, gbn_ovh_theo, ":", color=C_GBN, lw=1.5,
             label=r"Theory GBN ($\frac{Wp}{1-p+Wp}$)")

    for arq, lbl, col, mk in [("gbn", "Go-Back-N (measured)", C_GBN, "o"),
                              ("sr", "Selective Repeat (measured)", C_SR, "s"),
                              ("sw", "Stop-and-Wait (measured)", C_SW, "^")]:
        xs = [float(r["loss_data"]) * 100.0 for r in d_def[arq]]
        ovhs = [float(r["retx_overhead"]) * 100.0 for r in d_def[arq]]
        us = [float(r["utilization"]) * 100.0 for r in d_def[arq]]
        ax1.plot(xs, ovhs, marker=mk, color=col, lw=1.8, ms=6.5, label=lbl)
        ax2.plot(xs, us, marker=mk, color=col, lw=1.8, ms=6.5, label=lbl.replace(" (measured)", ""))

    ax1.set_xticks([0, 5, 10])
    ax1.set_xlabel("Data packet loss probability (%)")
    ax1.set_ylabel("Retransmission overhead (%)")
    ax1.set_title("(a) Retransmission Overhead vs. Loss")
    ax1.grid(True)
    ax1.legend(loc="upper left", fontsize=8)

    ax2.set_xticks([0, 5, 10])
    ax2.set_ylim(0, 108)
    ax2.set_xlabel("Data packet loss probability (%)")
    ax2.set_ylabel("Link utilization (%)")
    ax2.set_title("(b) Link Utilization vs. Loss")
    ax2.grid(True)
    ax2.legend(loc="upper right")
    save_fig(fig, out_dir, "exp2_loss_overhead")

    # Figure 6: GBN 10% loss Default vs Pure RFC 6298 RTO Backoff
    tr_def = load_rtt_csv(os.path.join(runs_dir, "exp2", "gbn_loss0.10_s1", "rtt.csv"))
    tr_alt = load_rtt_csv(os.path.join(alt_dir, "exp2", "gbn_loss0.10_s1", "rtt.csv"))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.2), constrained_layout=True)

    for ax, tr, title in [
        (ax1, tr_def, "(a) Default (--backoff-reset 1): T = 8.95 s"),
        (ax2, tr_alt, "(b) Pure RFC 6298 (--backoff-reset 0): T = 308.15 s"),
    ]:
        # Build step curve across both RTT and TIMEOUT events sorted by time
        pts_t, pts_rto = [], []
        csv_p = os.path.join(runs_dir if ax is ax1 else alt_dir, "exp2", "gbn_loss0.10_s1", "rtt.csv")
        with open(csv_p, newline="") as f:
            for r in csv.DictReader(f):
                pts_t.append(float(r["t_ms"]) / 1000.0)
                pts_rto.append(float(r["rto_ms"]))
        ax.plot(tr["t"], tr["rtt"], "o", color=C_GBN, ms=3.2, alpha=0.7, label="Valid RTT sample (Karn)")
        ax.step(pts_t, pts_rto, where="post", color=C_AMBER, lw=1.9, label="RTO (ms)")
        for idx, tt in enumerate(tr["to_t"]):
            ax.axvline(tt, color=C_TIMEOUT, alpha=0.22, lw=0.8,
                       label="Timeout" if idx == 0 else None)
        ax.set_yscale("log")
        ax.set_ylim(30, 90000)
        ax.set_xlabel("Elapsed transfer time (s)")
        ax.set_ylabel("Milliseconds (log scale)")
        ax.set_title(title)
        ax.grid(True, which="both")
        ax.legend(loc="upper left", fontsize=8)
    save_fig(fig, out_dir, "exp2_gbn_rto_backoff")


# ---------------------------------------------------------------------- Exp 3
def plot_exp3(runs_dir, out_dir):
    rows = load_csv(os.path.join(runs_dir, "exp3", "exp3_summary.csv"))
    groups = {"sw_1": [], "sr_16": [], "sr_64": []}
    for r in rows:
        key = f"{r['arq']}_{r['window']}"
        groups[key].append(r)
    for k in groups:
        groups[k].sort(key=lambda r: float(r["delay_fwd_ms"]))

    delays = [20, 50, 100, 200]
    d_cont = np.linspace(20, 200, 80)

    # Figure 7: Utilization & Goodput vs Propagation Delay
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3), constrained_layout=True)
    for key, W, lbl, col, mk in [
        ("sr_64", 64, "SR W=64", C_SR, "s"),
        ("sr_16", 16, "SR W=16", C_GBN, "o"),
        ("sw_1", 1, "Stop-and-Wait", C_SW, "^"),
    ]:
        xs = [float(r["delay_fwd_ms"]) for r in groups[key]]
        us = [float(r["utilization"]) * 100.0 for r in groups[key]]
        gps = [float(r["goodput_bps"]) / 1e3 for r in groups[key]]
        ax1.plot(xs, us, marker=mk, color=col, lw=1.9, ms=6.5, label=f"{lbl} (measured)")
        ax2.plot(xs, gps, marker=mk, color=col, lw=1.9, ms=6.5, label=f"{lbl} (measured)")

        u_th = [theory.ideal_model(W, float(d))["utilization"] * 100.0 for d in d_cont]
        gp_th = [theory.ideal_model(W, float(d))["goodput_bps"] / 1e3 for d in d_cont]
        ax1.plot(d_cont, u_th, "--", color=col, lw=1.1, alpha=0.6, label=f"{lbl} (theory)")
        ax2.plot(d_cont, gp_th, "--", color=col, lw=1.1, alpha=0.6)

    ax1.set_xticks(delays)
    ax1.set_ylim(0, 110)
    ax1.set_xlabel("One-way propagation delay $d$ (ms), jitter = 10%")
    ax1.set_ylabel("Link utilization (%)")
    ax1.set_title("(a) Link Utilization vs. Propagation Delay")
    ax1.grid(True)
    ax1.legend(loc="center left", bbox_to_anchor=(0.02, 0.45), fontsize=7.8, ncol=1)

    ax2.set_xticks(delays)
    ax2.set_ylim(0, 1120)
    ax2.set_xlabel("One-way propagation delay $d$ (ms), jitter = 10%")
    ax2.set_ylabel("Goodput (kbit/s)")
    ax2.set_title("(b) Goodput vs. Propagation Delay")
    ax2.grid(True)
    # Show BDP annotations cleanly along top band
    for d in delays:
        ws = theory.bdp_packets(d)
        ax2.text(d, 1045, f"W*={ws}", ha="center", fontsize=8, color=C_MUTED,
                 bbox=dict(boxstyle="round,pad=0.18", fc="#F8F9FA", ec="#DDDDDD", lw=0.6))
    save_fig(fig, out_dir, "exp3_delay_util")

    # Figure 8: 2x2 RTT & RTO Tracking
    panels = [
        ("sw_d200_s1", "(a) SW, $d=200$ ms ($\\pm 20$ ms jitter) — 0 TOs"),
        ("sr_w16_d200_s1", "(b) SR $W=16$, $d=200$ ms ($\\pm 20$ ms) — 1 TO"),
        ("sr_w64_d20_s1", "(c) SR $W=64$, $d=20$ ms ($\\pm 2$ ms) — 53 spurious TOs"),
        ("sr_w64_d200_s1", "(d) SR $W=64$, $d=200$ ms ($\\pm 20$ ms) — 0 TOs"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(11.4, 7.2), constrained_layout=True)
    for ax, (run_name, title) in zip(axes.flat, panels):
        tr = load_rtt_csv(os.path.join(runs_dir, "exp3", run_name, "rtt.csv"))
        ax.plot(tr["t"], tr["rtt"], "o", color=C_GBN, ms=2.6, alpha=0.6, label="RTT sample")
        ax.plot(tr["t"], tr["srtt"], "-", color=C_SR, lw=1.6, label="SRTT")
        ax.step(tr["t"], tr["rto"], where="post", color=C_AMBER, lw=1.7, label="RTO")
        for idx, tt in enumerate(tr["to_t"]):
            ax.axvline(tt, color=C_TIMEOUT, alpha=0.25, lw=0.8,
                       label="Timeout" if idx == 0 else None)
        ax.set_title(title, fontsize=10.5)
        ax.set_xlabel("Elapsed time (s)")
        ax.set_ylabel("Milliseconds (ms)")
        ax.grid(True)
        ax.legend(loc="best", fontsize=7.8)
    save_fig(fig, out_dir, "exp3_rtt_rto_tracking")


# ---------------------------------------------------------------------- Exp 4
def plot_exp4(runs_dir, alt_dir, out_dir):
    rows = load_csv(os.path.join(runs_dir, "exp4", "exp4_summary.csv"))
    by_key = {(r["arq"], r["run"].split("_", 1)[1].rsplit("_s", 1)[0]): r for r in rows}

    imps = [
        ("corrupt", "Corruption\n(5%)"),
        ("reorder", "Reordering\n(5%)"),
        ("duplicate", "Duplication\n(5%)"),
        ("loss_ack", "ACK Loss\n(5%)"),
    ]
    x = np.arange(len(imps))
    w = 0.25

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4), constrained_layout=True)
    for offset, arq, lbl, col in [(-w, "sw", "Stop-and-Wait", C_SW),
                                  (0.0, "gbn", "Go-Back-N (W=16)", C_GBN),
                                  (w, "sr", "Selective Repeat (W=16)", C_SR)]:
        us = [float(by_key[(arq, k)]["utilization"]) * 100.0 for k, _ in imps]
        ovhs = [float(by_key[(arq, k)]["retx_overhead"]) * 100.0 for k, _ in imps]
        b1 = ax1.bar(x + offset, us, width=w, color=col, label=lbl, edgecolor="white", lw=0.6)
        b2 = ax2.bar(x + offset, ovhs, width=w, color=col, label=lbl, edgecolor="white", lw=0.6)
        for bar, val in zip(b1, us):
            ax1.text(bar.get_x() + bar.get_width() / 2, val + 1.5, f"{val:.1f}%",
                     ha="center", va="bottom", fontsize=7.3)
        for bar, val in zip(b2, ovhs):
            ax2.text(bar.get_x() + bar.get_width() / 2, val + 1.0, f"{val:.1f}%",
                     ha="center", va="bottom", fontsize=7.3)

    ax1.axhline(98.14, color=C_THEORY, ls="--", lw=1.1, label="Ideal pipelined (98.1%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl in imps])
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("Link utilization (%)")
    ax1.set_title("(a) Link Utilization Under 5% Impairments (All SHA-256 Pass)")
    ax1.grid(True, axis="y")
    ax1.legend(loc="upper left", fontsize=8)

    ax2.set_xticks(x)
    ax2.set_xticklabels([lbl for _, lbl in imps])
    ax2.set_ylim(0, 66)
    ax2.set_ylabel("Retransmission overhead (%)")
    ax2.set_title("(b) Retransmission Overhead by Impairment Type")
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper right", fontsize=8)
    save_fig(fig, out_dir, "exp4_impairments")


# ---------------------------------------------------------------------- Exp 5
def plot_exp5(runs_dir, out_dir):
    rows = load_csv(os.path.join(runs_dir, "exp5", "exp5_summary.csv"))
    cases = [
        ("sr", 3, 5, 4, "SR, k=3 (M=8)\nLimit: W ≤ 4"),
        ("gbn", 3, 8, 7, "GBN, k=3 (M=8)\nLimit: W ≤ 7"),
        ("sr", 4, 9, 8, "SR, k=4 (M=16)\nLimit: W ≤ 8"),
        ("gbn", 4, 16, 15, "GBN, k=4 (M=16)\nLimit: W ≤ 15"),
    ]
    lookup = {}
    for r in rows:
        if r["run"].endswith("_rep2"):
            continue
        lookup[(r["arq"], int(r["k"]), int(r["window"]))] = r["integrity"] == "True"

    # Figure 10: Pass/Fail Boundary Matrix
    fig, ax = plt.subplots(figsize=(10.6, 3.8), constrained_layout=True)
    y_positions = [3, 2, 1, 0]
    for y, (arq, k, wmax_run, wlimit, label) in zip(y_positions, cases):
        for w in range(1, wmax_run + 1):
            ok = lookup[(arq, k, w)]
            fc = "#2ECC71" if ok else "#E74C3C"
            rect = mpatches.FancyBboxPatch((w - 0.43, y - 0.34), 0.86, 0.68,
                                           boxstyle="round,pad=0.02,rounding_size=0.08",
                                           facecolor=fc, edgecolor="white", lw=1.0, alpha=0.9)
            ax.add_patch(rect)
            txt = "OK" if ok else "FAIL"
            ax.text(w, y, f"W={w}\n{txt}", ha="center", va="center",
                    fontsize=7.2, fontweight="bold", color="white")
        # Theoretical boundary line between wlimit and wlimit + 1
        ax.plot([wlimit + 0.5, wlimit + 0.5], [y - 0.44, y + 0.44],
                color=C_THEORY, lw=2.2, ls="--")

    ax.set_xlim(0.4, 16.6)
    ax.set_ylim(-0.6, 3.6)
    ax.set_yticks(y_positions)
    ax.set_yticklabels([c[4] for c in cases], fontsize=9)
    ax.set_xticks(range(1, 17))
    ax.set_xlabel("Configured Window Size $W$")
    ax.set_title("Experiment 5 — Sequence-Number Window Limit Verification (Green = SHA-256 Intact, Red = Corrupted)")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ok_p = mpatches.Patch(color="#2ECC71", label="SHA-256 Match (Intact)")
    fail_p = mpatches.Patch(color="#E74C3C", label="SHA-256 Mismatch (Aliasing)")
    lim_l = plt.Line2D([0], [0], color=C_THEORY, lw=2.2, ls="--", label="Theoretical Limit ($2^{k-1}$ or $2^k-1$)")
    ax.legend(handles=[ok_p, fail_p, lim_l], loc="upper right", fontsize=8.5)
    save_fig(fig, out_dir, "exp5_seqlimit_matrix")

    # Figure 11: Aliasing Reconstruction from Logs
    def extract_aliasing(run_path):
        _, S = metrics.parse_log(os.path.join(run_path, "sender.log"))
        _, R = metrics.parse_log(os.path.join(run_path, "receiver.log"))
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

    sr_alias = extract_aliasing(os.path.join(runs_dir, "exp5", "sr_k3_w5"))
    gbn_alias = extract_aliasing(os.path.join(runs_dir, "exp5", "gbn_k3_w8"))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.6, 5.4), constrained_layout=True)

    for ax, title, entries, rcv_win in [
        (ax1, "Selective Repeat (k=3, M=8, W=5): ACKs 100–104 dropped → Receiver window [105, 110)", sr_alias, range(105, 110)),
        (ax2, "Go-Back-N (k=3, M=8, W=8): ACKs 100–107 dropped → Receiver expects abs=108 (advances 108→115)", gbn_alias, range(108, 116)),
    ]:
        # Top row (y=1.0): retransmitted sender packets; Bottom row (y=0.0): receiver slots
        all_abs = sorted(set([e[0] for e in entries] + list(rcv_win)))
        x_map = {a: i for i, a in enumerate(all_abs)}
        for a, seq, ev, rx_abs in entries:
            xi = x_map[a]
            rect = mpatches.FancyBboxPatch((xi - 0.38, 0.85), 0.76, 0.42,
                                           boxstyle="round,pad=0.02,rounding_size=0.06",
                                           facecolor="#EBF3FA", edgecolor=C_GBN, lw=1.1)
            ax.add_patch(rect)
            ax.text(xi, 1.06, f"abs {a}\nseq={seq}", ha="center", va="center", fontsize=7.5, color="#1A252F")

        for a in all_abs:
            xi = x_map[a]
            in_win = a in rcv_win
            fc = "#FDECEC" if in_win else "#F2F4F4"
            ec = C_TIMEOUT if in_win else "#AAB7B8"
            rect = mpatches.FancyBboxPatch((xi - 0.38, -0.22), 0.76, 0.42,
                                           boxstyle="round,pad=0.02,rounding_size=0.06",
                                           facecolor=fc, edgecolor=ec, lw=1.1)
            ax.add_patch(rect)
            ax.text(xi, -0.01, f"slot {a}\nseq={a % 8}", ha="center", va="center",
                    fontsize=7.5, color=C_TIMEOUT if in_win else "#555555")

        # Draw arrows from RETX to receiver interpretation
        for a, seq, ev, rx_abs in entries:
            if rx_abs is None:
                continue
            x0, x1 = x_map[a], x_map[rx_abs]
            is_alias = (ev == "RECV_NEW" and rx_abs != a)
            col = C_TIMEOUT if is_alias else C_SR
            lw = 1.8 if is_alias else 1.2
            ls = "-" if is_alias else ":"
            ax.annotate("", xy=(x1, 0.22), xytext=(x0, 0.83),
                        arrowprops=dict(arrowstyle="->", color=col, lw=lw, ls=ls,
                                        connectionstyle="arc3,rad=0.05" if x0 != x1 else "arc3,rad=0"))

        ax.set_xlim(-0.7, len(all_abs) - 0.3)
        ax.set_ylim(-0.38, 1.42)
        ax.set_xticks([])
        ax.set_yticks([1.06, -0.01])
        ax.set_yticklabels(["Sender\nRETX", "Receiver\nBuffer"], fontsize=8.5, fontweight="bold")
        ax.tick_params(axis="y", length=0)
        ax.set_title(title, fontsize=10)
        for sp in ("top", "right", "bottom", "left"):
            ax.spines[sp].set_visible(False)

    p_alias = plt.Line2D([0], [0], color=C_TIMEOUT, lw=1.9, label="Mis-sequenced as RECV_NEW (corrupts file)")
    p_dup = plt.Line2D([0], [0], color=C_SR, lw=1.2, ls=":", label="Recognized as RECV_DUP (harmless)")
    ax1.legend(handles=[p_alias, p_dup], loc="upper right", fontsize=8)
    save_fig(fig, out_dir, "exp5_aliasing_timeline")


# ---------------------------------------------------------------------- FSM Diagrams
def render_fsm_pngs(fsm_src_dir, fsm_out_dir):
    """Render clean, non-overlapping FSM diagrams (PNG, PDF, SVG) via plot_fsm."""
    plot_fsm.render_all(fsm_out_dir)
    print(f"  rendered 6 FSM diagrams (PNG/PDF/SVG) into {fsm_out_dir}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--alt", default=os.path.join("runs", "alt_pure_rfc6298"))
    ap.add_argument("--out", default=os.path.join("report", "figures"))
    ap.add_argument("--fsm-src", default=os.path.join("docs", "fsm"))
    args = ap.parse_args()

    print("Generating experiment figures...")
    plot_exp1(args.runs, args.out)
    plot_exp2(args.runs, args.alt, args.out)
    plot_exp3(args.runs, args.out)
    plot_exp4(args.runs, args.alt, args.out)
    plot_exp5(args.runs, args.out)

    print("Rendering FSM diagrams...")
    render_fsm_pngs(args.fsm_src, os.path.join(args.out, "fsm"))


if __name__ == "__main__":
    main()
