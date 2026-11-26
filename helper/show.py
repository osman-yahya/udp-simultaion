#!/usr/bin/env python3
"""Pretty-print one run (or a comparison table of several runs).

usage: helper/show.py RUN_DIR
       helper/show.py --table RUN_DIR [RUN_DIR ...]
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
import metrics  # noqa: E402

G, R, Y, D, B, X = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[1m", "\033[0m"
if not sys.stdout.isatty():
    G = R = Y = D = B = X = ""


def load(d):
    p = os.path.join(d, "summary.json")
    if not os.path.exists(p):
        s = metrics.compute(d)
    else:
        with open(p) as f:
            s = json.load(f)
    return s


def fmt(v, unit="", nd=3):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}{unit}"
    return f"{v}{unit}"


def one(d):
    s = load(d)
    ok = s.get("integrity")
    sc = s.get("scenario", {})
    imp = {k: v for k, v in sc.items()
           if k in ("loss_data", "loss_ack", "corrupt", "duplicate", "reorder") and float(v) > 0}
    print(f"{B}{os.path.basename(d)}{X}  {D}{d}{X}")
    print(f"  protocol     {s['arq']}  W={s['window']}  k={s['k']}  payload={s['payload']}")
    print(f"  link         {float(sc.get('rate_fwd_bps', 0)) / 1e6:g} Mbit/s, delay {sc.get('delay_fwd_ms')}/"
          f"{sc.get('delay_rev_ms')} ms, jitter {sc.get('jitter_fwd_ms')} ms, queue {sc.get('queue_cap')}, "
          f"seed {sc.get('seed')}")
    if imp:
        print("  impairments  " + ", ".join(f"{k}={v}" for k, v in imp.items()))
    for r in s.get("rules", []):
        print(f"  {D}{r}{X}")
    print(f"  integrity    {G + 'OK  (SHA-256 match)' if ok else R + 'MISMATCH'}{X}"
          + (f"   {R}sender: {s.get('sender_fail_reason')}{X}" if s.get("sender_fail_reason") else ""))
    print(f"  completion   {fmt(s['completion_s'], ' s')}     goodput {fmt((s['goodput_bps'] or 0) / 1e3, ' kbit/s', 1)}"
          f"     utilization {fmt((s['utilization'] or 0) * 100, ' %', 1)}")
    print(f"  sends        {s['data_sends']} new + {s['data_retx']} retx   (overhead {fmt(s['retx_overhead'] * 100, ' %', 1)},"
          f" {s['timeouts']} timeouts, {s['retx_already_received']} spurious)")
    print(f"  RTT          min {fmt(s['rtt_min_ms'], '', 1)} / mean {fmt(s['rtt_mean_ms'], '', 1)} / "
          f"max {fmt(s['rtt_max_ms'], '', 1)} ms   ({s['rtt_samples']} samples, final RTO {fmt(s['rto_final_ms'], ' ms', 1)})")
    drops = s.get("emu_drops") or {}
    em = []
    if drops:
        em.append("drops " + ", ".join(f"{k}={v}" for k, v in sorted(drops.items())))
    for ev in ("corrupt", "dup", "hold", "delay_rule"):
        c = s.get(f"emu_{ev}", {})
        if c.get("fwd") or c.get("rev"):
            em.append(f"{ev} fwd={c.get('fwd')} rev={c.get('rev')}")
    if em:
        print("  emulator     " + "; ".join(em))
    print(f"  receiver     new={s['rcv_recv_new']} dup={s['rcv_recv_dup']} discard={s['rcv_discard']} "
          f"corrupt-detected={s['rcv_corrupt_detected']} acks={s['rcv_ack_send']}   "
          f"sender: ack-corrupt={s['ack_corrupt_detected']} ack-ignored={s['ack_ignored']}")


def table(dirs):
    rows = [load(d) for d in dirs]
    hdr = ["arq", "W", "complete(s)", "goodput(kb/s)", "util(%)", "retx", "timeouts", "spurious", "rtt mean", "integrity"]
    print("  ".join(f"{h:>13}" for h in hdr))
    for s in rows:
        vals = [s["arq"], s["window"], fmt(s["completion_s"]), fmt((s["goodput_bps"] or 0) / 1e3, "", 1),
                fmt((s["utilization"] or 0) * 100, "", 1), s["data_retx"], s["timeouts"],
                s["retx_already_received"], fmt(s["rtt_mean_ms"], "", 1),
                "OK" if s["integrity"] else "MISMATCH"]
        print("  ".join(f"{str(v):>13}" for v in vals))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] == "--table":
        table(sys.argv[2:])
    else:
        for d in sys.argv[1:]:
            one(d.rstrip("/"))
