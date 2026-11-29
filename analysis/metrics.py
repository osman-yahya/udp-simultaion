#!/usr/bin/env python3
"""Compute the metrics of one run from its logs (standard library only).

usage: analysis/metrics.py RUN_DIR [--print]

Reads RUN_DIR/{sender,receiver,emulator}.log (+ params.txt, received.bin) and writes
  RUN_DIR/summary.json   all metrics and counters
  RUN_DIR/rtt.csv        RTT samples and RTO changes over time

Metric definitions (exactly what this script computes):
  completion_s     t(first sender ACK_RECV with base == total) - t(first sender SEND)
  goodput_bps      file_bytes * 8 / completion_s
  retx_overhead    sum(bytes of RETX) / sum(bytes of SEND + RETX)       (DATA datagrams only)
  utilization      sum(tx_end - tx_start) over emulator SCHED lines with dir=fwd, type=DATA,
                   retx=0 and copy=0 (first transmissions, emulator duplicates excluded)
                   divided by completion time
  integrity        SHA-256(original file) == SHA-256(received.bin)
"""
import csv
import hashlib
import json
import os
import sys

COLS = ["t_us", "prog", "event", "dir", "type", "seq", "abs", "plen", "bytes", "info"]


def parse_log(path):
    """Return (header_lines, events). Each event is a dict; info is parsed into ev['i']."""
    hdr, evs = [], []
    if not os.path.exists(path):
        return hdr, evs
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            if line.startswith("#"):
                hdr.append(line[2:])
                continue
            parts = line.split(",", 9)
            if len(parts) < 10:
                continue
            ev = dict(zip(COLS, parts))
            ev["t"] = int(ev["t_us"])
            info = {}
            if ev["info"]:
                for kv in ev["info"].split(";"):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        info[k] = v
            ev["i"] = info
            evs.append(ev)
    return hdr, evs


def header_kv(hdr, prefix):
    for h in hdr:
        if h.startswith(prefix):
            return dict(kv.split("=", 1) for kv in h[len(prefix):].split() if "=" in kv)
    return {}


def ival(s, default=None):
    try:
        return int(s)
    except (TypeError, ValueError):
        return default


def sha256(path):
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def compute(run_dir):
    s_hdr, S = parse_log(os.path.join(run_dir, "sender.log"))
    r_hdr, R = parse_log(os.path.join(run_dir, "receiver.log"))
    e_hdr, E = parse_log(os.path.join(run_dir, "emulator.log"))
    scfg = header_kv(s_hdr, "config ")
    out = {"run_dir": run_dir}
    out["arq"] = scfg.get("arq")
    out["window"] = ival(scfg.get("window"))
    out["k"] = ival(scfg.get("k"))
    out["payload"] = ival(scfg.get("payload"))
    file_bytes = ival(scfg.get("file_bytes"), 0)
    total = ival(scfg.get("total_pkts"), 0)
    out["file_bytes"] = file_bytes
    out["total_pkts"] = total
    scen = {}
    for h in e_hdr:
        if h.startswith("scenario ") and "=" in h and not h.startswith("scenario rule"):
            k, v = h[len("scenario "):].split("=", 1)
            scen[k.strip()] = v.strip()
    out["scenario"] = scen
    out["rules"] = [h[len("scenario "):] for h in e_hdr if h.startswith("scenario rule")]

    # ---------------------------------------------------------------- sender
    sends = [e for e in S if e["event"] == "SEND"]
    retxs = [e for e in S if e["event"] == "RETX"]
    t0 = sends[0]["t"] if sends else None
    t_end = None
    for e in S:
        if e["event"] == "ACK_RECV" and ival(e["i"].get("base")) == total:
            t_end = e["t"]
            break
    done = any(e["event"] == "DONE" for e in S)
    fail = next((e["i"].get("reason") for e in S if e["event"] == "FAIL"), None)
    out["sender_done"] = done
    out["sender_fail_reason"] = fail
    if t0 is not None and t_end is not None:
        comp = (t_end - t0) / 1e6
    elif total == 0 and done:
        comp = 0.0
    else:
        comp = None
    out["completion_s"] = comp
    out["goodput_bps"] = (file_bytes * 8 / comp) if comp else None

    b_send = sum(ival(e["bytes"], 0) for e in sends)
    b_retx = sum(ival(e["bytes"], 0) for e in retxs)
    out["data_sends"] = len(sends)
    out["data_retx"] = len(retxs)
    out["bytes_send"] = b_send
    out["bytes_retx"] = b_retx
    out["retx_overhead"] = b_retx / (b_send + b_retx) if (b_send + b_retx) else 0.0
    out["timeouts"] = sum(1 for e in S if e["event"] == "TIMEOUT" and e["type"] == "DATA")
    out["start_retx"] = sum(1 for e in S if e["event"] == "START_RETX")
    out["ack_recv"] = sum(1 for e in S if e["event"] == "ACK_RECV")
    out["ack_ignored"] = sum(1 for e in S if e["event"] == "ACK_IGNORED")
    out["ack_corrupt_detected"] = sum(1 for e in S if e["event"] == "ACK_CORRUPT")

    # RTT / RTO time series
    rtt_rows = []
    for e in S:
        if e["event"] == "RTT":
            i = e["i"]
            rtt_rows.append([(e["t"] - (t0 or e["t"])) / 1e3, "RTT", e["abs"], int(i["r"]) / 1e3,
                             float(i["srtt"]) / 1e3, float(i["rttvar"]) / 1e3,
                             int(i["rto_raw"]) / 1e3, int(i["rto"]) / 1e3])
        elif e["event"] == "TIMEOUT" and e["type"] == "DATA":
            i = e["i"]
            rtt_rows.append([(e["t"] - (t0 or e["t"])) / 1e3, "TIMEOUT", e["abs"], "", "", "",
                             "", int(i["rto_new"]) / 1e3])
    with open(os.path.join(run_dir, "rtt.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_ms", "event", "abs", "rtt_ms", "srtt_ms", "rttvar_ms", "rto_raw_ms", "rto_ms"])
        w.writerows(rtt_rows)
    rtts = [r[3] for r in rtt_rows if r[1] == "RTT"]
    out["rtt_samples"] = len(rtts)
    out["rtt_min_ms"] = min(rtts) if rtts else None
    out["rtt_mean_ms"] = sum(rtts) / len(rtts) if rtts else None
    out["rtt_max_ms"] = max(rtts) if rtts else None
    out["rto_final_ms"] = rtt_rows[-1][7] if rtt_rows else None

    # -------------------------------------------------------------- emulator
    sched_new = [e for e in E if e["event"] == "SCHED" and e["dir"] == "fwd" and e["type"] == "DATA"
                 and e["i"].get("retx") == "0" and e["i"].get("copy") == "0"]
    busy_us = sum(int(e["i"]["tx_end"]) - int(e["i"]["tx_start"]) for e in sched_new)
    out["utilization"] = (busy_us / 1e6 / comp) if comp else None
    busy_all = sum(int(e["i"]["tx_end"]) - int(e["i"]["tx_start"]) for e in E
                   if e["event"] == "SCHED" and e["dir"] == "fwd")
    out["link_busy_fraction_all"] = (busy_all / 1e6 / comp) if comp else None

    drops = {}
    for e in E:
        if e["event"] == "DROP":
            key = f"{e['dir']}_{e['type']}_{e['i'].get('reason')}"
            drops[key] = drops.get(key, 0) + 1
    out["emu_drops"] = drops
    for name in ("CORRUPT", "DUP", "HOLD", "DELAY_RULE"):
        out[f"emu_{name.lower()}"] = {d: sum(1 for e in E if e["event"] == name and e["dir"] == d)
                                      for d in ("fwd", "rev")}
    out["emu_in"] = {d: sum(1 for e in E if e["event"] == "IN" and e["dir"] == d) for d in ("fwd", "rev")}
    lates = [ival(e["i"].get("late_us"), 0) for e in E if e["event"] == "OUT"]
    out["emu_late_us_mean"] = sum(lates) / len(lates) if lates else None
    out["emu_late_us_max"] = max(lates) if lates else None

    # ------------------------------------------------------- spurious retx
    # (a) RETX of a packet whose previous copy the emulator neither dropped nor corrupted
    fate = {}  # DATA type-index (tidx) -> 'drop' | 'corrupt' | 'ok'
    pid2tidx = {}
    for e in E:
        if e["dir"] != "fwd" or e["type"] != "DATA":
            continue
        if e["event"] == "IN":
            t = int(e["i"]["tidx"])
            pid2tidx[e["i"]["pid"]] = t
            fate[t] = "ok"
        elif e["event"] in ("DROP", "CORRUPT") and e["i"].get("copy", "0") == "0":
            t = pid2tidx.get(e["i"]["pid"])
            if t is not None and fate.get(t) == "ok":
                fate[t] = "drop" if e["event"] == "DROP" else "corrupt"
    last_tx = {}
    spurious_emu = 0
    # (b) RETX of a packet the receiver had already accepted before the RETX was sent
    accepted_at = {}
    for e in R:
        if e["event"] == "RECV_NEW":
            a = ival(e["abs"])
            accepted_at.setdefault(a, e["t"])
    spurious_rcv = 0
    for e in S:
        if e["event"] not in ("SEND", "RETX"):
            continue
        a = ival(e["abs"])
        tx = ival(e["i"].get("tx"))
        if e["event"] == "RETX":
            prev = last_tx.get(a)
            if prev is not None and fate.get(prev) == "ok":
                spurious_emu += 1
            if a in accepted_at and accepted_at[a] < e["t"]:
                spurious_rcv += 1
        last_tx[a] = tx
    out["retx_prev_copy_intact"] = spurious_emu
    out["retx_already_received"] = spurious_rcv

    # -------------------------------------------------------------- receiver
    for name in ("RECV_NEW", "RECV_DUP", "DISCARD", "CORRUPT", "MALFORMED", "ACK_SEND"):
        out[f"rcv_{name.lower()}"] = sum(1 for e in R if e["event"] == name)
    out["rcv_corrupt_detected"] = out["rcv_corrupt"] + out["rcv_malformed"]
    out["receiver_done"] = any(e["event"] == "DONE" for e in R)
    out["config_mismatch"] = any(e["event"] == "CONFIG_MISMATCH" for e in R)

    # ------------------------------------------------------------- integrity
    params = {}
    p = os.path.join(run_dir, "params.txt")
    if os.path.exists(p):
        with open(p) as f:
            for line in f:
                if "=" in line and " " not in line.split("=", 1)[0]:
                    k, v = line.rstrip("\n").split("=", 1)
                    params[k] = v
    result_kv = {}
    res_path = os.path.join(run_dir, "result.txt")
    if os.path.exists(res_path):
        with open(res_path) as f:
            for line in f:
                if "=" in line:
                    k, v = line.rstrip("\n").split("=", 1)
                    if v and v != "missing":
                        result_kv[k] = v
    orig = params.get("file") or scfg.get("file")
    out["sha256_original"] = (sha256(orig) if orig else None) or result_kv.get("sha256_original")
    out["sha256_received"] = sha256(os.path.join(run_dir, "received.bin")) or result_kv.get("sha256_received")
    out["integrity"] = (out["sha256_original"] is not None
                        and out["sha256_original"] == out["sha256_received"])
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    run_dir = sys.argv[1].rstrip("/")
    out = compute(run_dir)
    with open(os.path.join(run_dir, "summary.json"), "w") as f:
        json.dump(out, f, indent=2)
    if "--print" in sys.argv or sys.stdout.isatty():
        keys = ["arq", "window", "k", "completion_s", "goodput_bps", "utilization", "retx_overhead",
                "data_retx", "timeouts", "retx_already_received", "rtt_mean_ms", "integrity"]
        for k in keys:
            print(f"{k:24s} {out.get(k)}")


if __name__ == "__main__":
    main()
