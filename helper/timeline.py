#!/usr/bin/env python3
"""Merged three-column timeline (sender | emulator | receiver) of one run.

usage: helper/timeline.py RUN_DIR [N] [--from MS] [--all] [--only EVENT,EVENT]
  N          number of lines to print                          [40]
  --from MS  start at this time (ms after the first DATA send)
  --all      include the emulator's IN / SCHED / OUT lines (normally hidden)
  --only     show only these event names, e.g. --only TIMEOUT,RETX,DROP
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
from metrics import parse_log  # noqa: E402

W = 36
HIDE_E = {"IN", "SCHED", "OUT", "PEER", "EXIT"}
HIDE_R = {"DELIVER", "START_ACK_SEND"}
RED, YEL, GRN, DIM, RST = "\033[31m", "\033[33m", "\033[32m", "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    RED = YEL = GRN = DIM = RST = ""
BAD = {"DROP", "CORRUPT", "TIMEOUT", "RETX", "ACK_CORRUPT", "MALFORMED", "FAIL", "START_RETX"}
WARN = {"DUP", "HOLD", "RELEASE", "DELAY_RULE", "RECV_DUP", "DISCARD", "ACK_IGNORED"}


def label(e):
    ev, ty, seq, ab, i = e["event"], e["type"], e["seq"], e["abs"], e["i"]
    num = f"#{ab}" if ab else ""
    s = f"seq{seq}" if seq else ""
    if e["prog"] == "S":
        if ev in ("SEND", "RETX"):
            return f"{ev} {num} {s} ─▶"
        if ev == "ACK_RECV":
            return f"◀ ACK {seq} (base={i.get('base')})"
        if ev == "TIMEOUT":
            return f"TIMEOUT {num} rto→{int(i.get('rto_new', 0)) / 1000:.0f}ms"
        if ev == "RTT":
            return f"{DIM}rtt {int(i['r']) / 1000:.1f} rto {int(i['rto']) / 1000:.0f}ms{RST}"
        return f"{ev} {ty} {s}".strip()
    if e["prog"] == "E":
        arrow = "→" if e["dir"] == "fwd" else "←"
        extra = i.get("reason") or (f"bit {i['bit']}" if "bit" in i else "")
        if ev == "SCHED":
            extra = f"deliver@{(int(i['deliver_at']) - T0) / 1000:.1f}"
        return f"{arrow} {ev} {ty} {s} {extra}".strip()
    if ev == "RECV_NEW":
        return f"▶ {num} {s} new ({i.get('mode')})"
    if ev == "RECV_DUP":
        return f"▶ {num} {s} dup ({i.get('where')})"
    if ev == "ACK_SEND":
        return f"  ◀─ ACK {seq}"
    if ev == "DISCARD":
        return f"▶ {s} discard ({i.get('reason')})"
    return f"{ev} {s} {i.get('reason', '')}".strip()


def color(ev, txt):
    if ev in BAD:
        return RED + txt + RST
    if ev in WARN:
        return YEL + txt + RST
    if ev in ("DONE", "START_ACK_RECV"):
        return GRN + txt + RST
    return txt


def main():
    args = [a for a in sys.argv[1:]]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    d = args.pop(0).rstrip("/")
    n, t_from, show_all, only = 40, None, False, None
    while args:
        a = args.pop(0)
        if a == "--all":
            show_all = True
        elif a == "--from":
            t_from = float(args.pop(0))
        elif a == "--only":
            only = set(args.pop(0).split(","))
        else:
            n = int(a)
    evs = []
    for prog in ("sender", "emulator", "receiver"):
        evs += parse_log(os.path.join(d, prog + ".log"))[1]
    evs.sort(key=lambda e: e["t"])
    global T0
    sends = [e["t"] for e in evs if e["prog"] == "S" and e["event"] == "SEND"]
    T0 = sends[0] if sends else (evs[0]["t"] if evs else 0)
    print(f"{'t(ms)':>9}  {'SENDER':<{W}}{'EMULATOR':<{W}}RECEIVER")
    shown = 0
    for e in evs:
        ev = e["event"]
        if only is not None:
            if ev not in only:
                continue
        elif (e["prog"] == "E" and ev in HIDE_E and not show_all) or (e["prog"] == "R" and ev in HIDE_R):
            continue
        t = (e["t"] - T0) / 1000
        if t_from is not None and t < t_from:
            continue
        col = {"S": 0, "E": 1, "R": 2}[e["prog"]]
        line = " " * (W * col) + color(ev, label(e))
        print(f"{t:9.2f}  {line}")
        shown += 1
        if shown >= n:
            break


T0 = 0
if __name__ == "__main__":
    main()
