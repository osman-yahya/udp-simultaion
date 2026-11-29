#!/usr/bin/env python3
"""
Generate clean, non-overlapping publication-quality Finite State Machine (FSM)
diagrams for Stop-and-Wait, Go-Back-N, and Selective Repeat (sender & receiver).

Outputs .png (300 DPI), .pdf (vector), and .svg (vector) for all 6 FSMs into
report/figures/fsm/ (or a caller-specified directory).
"""

import argparse
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle


# Palette consistent with report figures
PALETTE = {
    "normal": {
        "face": "#eff6ff",
        "edge": "#1d4ed8",
        "text": "#0f172a",
        "sub": "#334155",
    },
    "linger": {
        "face": "#fffbeb",
        "edge": "#d97706",
        "text": "#0f172a",
        "sub": "#78350f",
    },
    "done": {
        "face": "#ecfdf5",
        "edge": "#15803d",
        "text": "#052e16",
        "sub": "#166534",
    },
    "fail": {
        "face": "#fef2f2",
        "edge": "#b91c1c",
        "text": "#450a0a",
        "sub": "#7f1d1d",
    },
    "loop_box": {
        "face": "#f8fafc",
        "edge": "#64748b",
        "header_bg": "#e2e8f0",
        "text": "#0f172a",
    },
}


def draw_state(ax, cx, cy, w, h, title, subtitle="", kind="normal", double_border=False):
    """Draw a rounded-rectangle state node centered at (cx, cy)."""
    style = PALETTE[kind]
    x0 = cx - w / 2.0
    y0 = cy - h / 2.0

    shadow = FancyBboxPatch(
        (x0 + 0.45, y0 - 0.45), w, h,
        boxstyle="round,pad=0.35,rounding_size=1.8",
        facecolor="#cbd5e1", edgecolor="none", alpha=0.45, zorder=1,
    )
    ax.add_patch(shadow)

    if double_border:
        outer = FancyBboxPatch(
            (x0 - 0.58, y0 - 0.58), w + 1.16, h + 1.16,
            boxstyle="round,pad=0.35,rounding_size=2.15",
            facecolor="none", edgecolor=style["edge"], linewidth=1.7, zorder=2,
        )
        ax.add_patch(outer)

    box = FancyBboxPatch(
        (x0, y0), w, h,
        boxstyle="round,pad=0.35,rounding_size=1.7",
        facecolor=style["face"], edgecolor=style["edge"], linewidth=1.9, zorder=3,
    )
    ax.add_patch(box)

    if subtitle:
        lines = subtitle.count("\n") + 1
        title_dy = 1.10 + 0.42 * lines
        sub_dy = -1.15 - 0.18 * (lines - 1)
        ax.text(
            cx, cy + title_dy, title,
            ha="center", va="center", fontsize=9.8, fontweight="bold",
            color=style["text"], zorder=4, family="sans-serif",
        )
        ax.text(
            cx, cy + sub_dy, subtitle,
            ha="center", va="center", fontsize=8.4,
            color=style["sub"], zorder=4, family="sans-serif", linespacing=1.28,
        )
    else:
        ax.text(
            cx, cy, title,
            ha="center", va="center", fontsize=9.8, fontweight="bold",
            color=style["text"], zorder=4, family="sans-serif",
        )


def draw_init_dot(ax, cx, cy, r=0.95):
    """Draw the UML-style filled start state dot."""
    dot = Circle((cx, cy), r, facecolor="#0f172a", edgecolor="#0f172a", zorder=4)
    ax.add_patch(dot)


def draw_edge(
    ax, p1, p2, label="", rad=0.0, label_pos=None,
    label_t=0.5, dy=0.0, dx=0.0, color="#334155", lw=1.45, fontsize=8.2,
):
    """Draw a directed transition arrow with an opaque pill background for its label."""
    arrow = FancyArrowPatch(
        p1, p2,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=5.8,head_width=3.4",
        color=color, linewidth=lw, shrinkA=0, shrinkB=0, zorder=2,
    )
    ax.add_patch(arrow)

    if label:
        if label_pos is not None:
            lx, ly = label_pos
        else:
            lx = p1[0] + (p2[0] - p1[0]) * label_t + dx
            ly = p1[1] + (p2[1] - p1[1]) * label_t + dy
        ax.text(
            lx, ly, label,
            ha="center", va="center", fontsize=fontsize, color="#0f172a",
            family="sans-serif", linespacing=1.22, zorder=6,
            bbox=dict(
                boxstyle="round,pad=0.32,rounding_size=0.45",
                facecolor="white", edgecolor="#cbd5e1", linewidth=0.8, alpha=0.98,
            ),
        )


def draw_self_loop_box(
    ax, state_cx, state_top_y, box_cx, box_y0, box_w, items,
    title="Self-Loop Transitions", arc_dx=3.3, accent="#475569",
):
    """
    Draw a single clean self-loop arc above a state paired with a roomy callout box.
    Items can be strings; multi-line strings (using '\n') are rendered cleanly with
    automatic vertical expansion so no lines ever crowd or clip.
    """
    subline_h = 2.05
    item_gap = 0.65
    header_h = 2.95
    pad_top = 1.45
    pad_bot = 1.15

    # Count total visual lines
    total_units = 0.0
    for idx, text in enumerate(items):
        n_lines = text.count("\n") + 1
        total_units += n_lines * subline_h
        if idx < len(items) - 1:
            total_units += item_gap

    box_h = header_h + pad_top + total_units + pad_bot
    x0 = box_cx - box_w / 2.0

    # Self-loop arc
    p_start = (state_cx - arc_dx, state_top_y + 0.40)
    p_end = (state_cx + arc_dx, state_top_y + 0.40)
    loop_arc = FancyArrowPatch(
        p_start, p_end,
        connectionstyle="arc3,rad=-0.85",
        arrowstyle="-|>,head_length=5.5,head_width=3.2",
        color=accent, linewidth=1.5, zorder=2,
    )
    ax.add_patch(loop_arc)

    arc_apex_y = state_top_y + 0.40 + arc_dx * 0.85
    if box_y0 - arc_apex_y > 0.5:
        ax.plot(
            [state_cx, box_cx], [arc_apex_y + 0.12, box_y0 - 0.15],
            linestyle=":", linewidth=1.25, color="#64748b", zorder=2,
        )

    style = PALETTE["loop_box"]
    card = FancyBboxPatch(
        (x0, box_y0), box_w, box_h,
        boxstyle="round,pad=0.28,rounding_size=1.25",
        facecolor=style["face"], edgecolor=style["edge"], linewidth=1.2, zorder=5,
    )
    ax.add_patch(card)

    hdr = FancyBboxPatch(
        (x0 + 0.08, box_y0 + box_h - header_h), box_w - 0.16, header_h - 0.08,
        boxstyle="round,pad=0.16,rounding_size=0.95",
        facecolor=style["header_bg"], edgecolor="none", zorder=5,
    )
    ax.add_patch(hdr)
    ax.text(
        box_cx, box_y0 + box_h - header_h / 2.0 - 0.04, title,
        ha="center", va="center", fontsize=8.5, fontweight="bold",
        color="#1e293b", zorder=6, family="sans-serif",
    )

    y_cursor = box_y0 + box_h - header_h - pad_top
    for idx, text in enumerate(items):
        lines = text.split("\n")
        for j, ln in enumerate(lines):
            prefix = f"{idx + 1}. " if (len(items) > 1 and j == 0) else ("     " if (len(items) > 1 and j > 0) else "")
            ax.text(
                x0 + 1.35, y_cursor, prefix + ln,
                ha="left", va="center", fontsize=8.3, color=style["text"],
                family="sans-serif", zorder=6,
            )
            y_cursor -= subline_h
        if idx < len(items) - 1:
            y_cursor -= item_gap


def setup_canvas(width=118, height=48, figsize=(11.8, 4.8), subtitle_bar=""):
    """Create an equal-aspect matplotlib canvas."""
    fig, ax = plt.subplots(figsize=figsize, dpi=300)
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.set_aspect("equal")
    ax.axis("off")
    if subtitle_bar:
        ax.text(
            width / 2.0, height - 1.6, subtitle_bar,
            ha="center", va="center", fontsize=10.8, fontweight="bold",
            color="#0f172a", family="sans-serif",
        )
    return fig, ax


def save_diagram(fig, out_dir, name, formats=("pdf",)):
    """Export diagram (vector PDF by default, or user-selected formats)."""
    os.makedirs(out_dir, exist_ok=True)
    for ext in formats:
        path = os.path.join(out_dir, f"{name}.{ext}")
        kwargs = {"bbox_inches": "tight", "pad_inches": 0.09, "facecolor": "white"}
        if ext == "png":
            kwargs["dpi"] = 300
        fig.savefig(path, **kwargs)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 1. Sender - Stop-and-Wait
# ---------------------------------------------------------------------------
def build_sender_sw(out_dir, formats=("pdf",)):
    fig, ax = setup_canvas(118, 47, (11.8, 4.7), "Sender FSM — Stop-and-Wait (W = 1)")

    draw_init_dot(ax, 3.3, 21.0)
    draw_state(ax, 20.0, 21.0, 18.5, 7.6, "HANDSHAKE", "START sent, timer", "normal")
    draw_state(ax, 46.8, 21.0, 17.5, 7.6, "READY", "send DATA(base)", "normal")
    draw_state(ax, 78.2, 21.0, 21.0, 7.6, "WAIT_ACK(base)", "timer = send + RTO", "normal")
    draw_state(ax, 108.0, 28.0, 14.2, 6.6, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 108.0, 9.8, 14.2, 6.6, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.3, 21.0), (10.3, 21.0), "send\nSTART", label_pos=(7.3, 24.4), fontsize=7.9)
    draw_edge(ax, (29.6, 21.0), (37.7, 21.0), "START_ACK /\nRTO = rto_init", label_pos=(33.7, 25.5), fontsize=8.0)
    draw_edge(ax, (55.9, 22.6), (67.3, 22.6), "send DATA(base)", label_pos=(61.6, 25.8), fontsize=8.1)
    draw_edge(
        ax, (67.3, 19.0), (55.9, 19.0),
        "ACK(base mod 2^k) /\nKarn sample, base++",
        rad=-0.22, label_pos=(61.6, 12.6), fontsize=8.0,
    )
    draw_edge(ax, (89.0, 23.0), (100.2, 27.2), "ACK of last\npacket", label_pos=(94.6, 28.3), fontsize=8.0)
    draw_edge(ax, (89.0, 18.8), (100.2, 11.0), "> max_retries", label_pos=(94.6, 13.8), fontsize=8.0, color="#991b1b")
    draw_edge(
        ax, (20.0, 16.8), (100.2, 8.2),
        "> max_retries", rad=0.14, label_pos=(57.5, 5.2), fontsize=8.0, color="#991b1b",
    )

    draw_self_loop_box(
        ax, state_cx=20.0, state_top_y=24.8, box_cx=20.0, box_y0=32.0, box_w=32.5,
        items=["timeout / RTO *= 2, resend START"],
        title="HANDSHAKE Self-Loop", arc_dx=2.8,
    )
    draw_self_loop_box(
        ax, state_cx=78.2, state_top_y=24.8, box_cx=75.0, box_y0=32.0, box_w=43.0,
        items=[
            "corrupt or old ACK / ignore",
            "timeout / RTO *= 2, retransmit (RETX)",
        ],
        title="WAIT_ACK Self-Loop Transitions", arc_dx=3.2,
    )

    save_diagram(fig, out_dir, "sender_sw", formats)


# ---------------------------------------------------------------------------
# 2. Receiver - Stop-and-Wait
# ---------------------------------------------------------------------------
def build_receiver_sw(out_dir, formats=("pdf",)):
    fig, ax = setup_canvas(118, 51, (11.8, 5.1), "Receiver FSM — Stop-and-Wait (W = 1)")

    draw_init_dot(ax, 3.3, 21.5)
    draw_state(ax, 15.5, 21.5, 14.8, 6.6, "WAIT_START", "", "normal")
    draw_state(ax, 15.5, 6.2, 23.5, 6.4, "CONFIG_MISMATCH", "exit 1", "fail", double_border=True)
    draw_state(ax, 50.0, 21.5, 23.5, 7.2, "WAIT_DATA(rcv_base)", "", "normal")
    draw_state(ax, 85.5, 21.5, 21.8, 7.4, "LINGER", "re-ACK, answer START", "linger")
    draw_state(ax, 110.2, 21.5, 11.8, 6.4, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 85.5, 6.2, 15.0, 6.4, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.3, 21.5), (7.7, 21.5))
    draw_edge(ax, (23.3, 21.5), (37.8, 21.5), "START ok /\nSTART_ACK", label_pos=(30.5, 25.2), fontsize=8.0)
    draw_edge(ax, (15.5, 17.8), (15.5, 10.1), "START, params differ", label_pos=(26.8, 13.8), fontsize=8.0, color="#991b1b")
    draw_edge(ax, (62.1, 21.5), (74.2, 21.5), "rcv_base == total /\nwrite file", label_pos=(68.2, 25.6), fontsize=7.9)
    draw_edge(ax, (96.8, 21.5), (103.6, 21.5), "linger_ms\nsilent", label_pos=(100.2, 25.2), fontsize=7.8)
    draw_edge(ax, (55.0, 17.5), (77.3, 7.2), "idle timeout", label_pos=(66.0, 10.8), fontsize=8.1, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=50.0, state_top_y=25.1, box_cx=39.5, box_y0=30.8, box_w=64.0,
        items=[
            "DATA(rcv_base mod 2^k) / store, deliver, ACK, rcv_base++",
            "DATA(rcv_base - 1) / re-ACK (duplicate)",
            "corrupt / drop, no ACK",
            "START / START_ACK",
        ],
        title="WAIT_DATA Self-Loop Transitions", arc_dx=3.3,
    )
    draw_self_loop_box(
        ax, state_cx=85.5, state_top_y=25.2, box_cx=94.0, box_y0=34.0, box_w=30.5,
        items=["any packet / re-ACK"],
        title="LINGER Self-Loop", arc_dx=2.8, accent="#b45309",
    )

    save_diagram(fig, out_dir, "receiver_sw", formats)


# ---------------------------------------------------------------------------
# 3. Sender - Go-Back-N
# ---------------------------------------------------------------------------
def build_sender_gbn(out_dir, formats=("pdf",)):
    fig, ax = setup_canvas(118, 49, (11.8, 4.9), "Sender FSM — Go-Back-N (Cumulative ACK, Single Base Timer)")

    draw_init_dot(ax, 3.3, 14.8)
    draw_state(ax, 17.5, 14.8, 16.5, 6.6, "HANDSHAKE", "", "normal")
    draw_state(ax, 54.5, 14.8, 30.5, 9.0, "RUNNING", "window [base, nextseq)\none timer for base", "normal")
    draw_state(ax, 104.0, 21.5, 14.5, 6.8, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 104.0, 7.6, 14.5, 6.8, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.3, 14.8), (8.8, 14.8))
    draw_edge(ax, (26.1, 14.8), (38.8, 14.8), "START_ACK", label_pos=(32.5, 17.9), fontsize=8.2)
    draw_edge(ax, (70.1, 16.8), (96.0, 21.1), "base == total", label_pos=(83.2, 22.0), fontsize=8.2)
    draw_edge(ax, (70.1, 12.5), (96.0, 8.4), "> max_retries\nconsecutive timeouts", label_pos=(83.0, 6.8), fontsize=8.0, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=54.5, state_top_y=19.3, box_cx=49.5, box_y0=26.6, box_w=78.5,
        items=[
            "nextseq < base + W / send DATA(nextseq), nextseq++ (start timer if stopped)",
            "ACK a, off = fwd(a, base) < nextseq - base /\nbase += off + 1, sample RTT if never retx, restart or stop timer",
            "ACK outside window / ignore",
            "timeout / RTO *= 2, resend all [base, nextseq)",
        ],
        title="RUNNING Self-Loop Transitions", arc_dx=3.8,
    )

    save_diagram(fig, out_dir, "sender_gbn", formats)


# ---------------------------------------------------------------------------
# 4. Receiver - Go-Back-N
# ---------------------------------------------------------------------------
def build_receiver_gbn(out_dir, formats=("pdf",)):
    fig, ax = setup_canvas(118, 46, (11.8, 4.6), "Receiver FSM — Go-Back-N (In-Order Accept Only)")

    draw_init_dot(ax, 3.3, 16.5)
    draw_state(ax, 15.5, 16.5, 14.8, 6.6, "WAIT_START", "", "normal")
    draw_state(ax, 47.5, 16.5, 23.0, 7.2, "WAIT_DATA(expected)", "", "normal")
    draw_state(ax, 85.5, 16.5, 16.0, 6.8, "LINGER", "", "linger")
    draw_state(ax, 110.0, 16.5, 12.0, 6.4, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 85.5, 5.4, 14.8, 6.4, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.3, 16.5), (7.7, 16.5))
    draw_edge(ax, (23.3, 16.5), (35.6, 16.5), "START ok /\nSTART_ACK", label_pos=(29.4, 20.1), fontsize=8.0)
    draw_edge(ax, (59.4, 16.5), (77.1, 16.5), "expected == total /\nwrite file", label_pos=(68.2, 20.1), fontsize=8.0)
    draw_edge(ax, (93.9, 16.5), (103.3, 16.5), "linger_ms\nsilent", label_pos=(98.6, 20.1), fontsize=7.9)
    draw_edge(ax, (53.5, 12.5), (77.5, 6.1), "idle timeout", label_pos=(65.0, 7.5), fontsize=8.1, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=47.5, state_top_y=20.1, box_cx=39.5, box_y0=26.6, box_w=70.5,
        items=[
            "s == expected mod 2^k / deliver, expected++, ACK(expected - 1)",
            "any other DATA / discard, ACK(expected - 1) if expected > 0",
            "corrupt / drop, no ACK",
        ],
        title="WAIT_DATA Self-Loop Transitions", arc_dx=3.4,
    )
    draw_self_loop_box(
        ax, state_cx=85.5, state_top_y=19.9, box_cx=96.0, box_y0=28.5, box_w=29.5,
        items=["DATA / ACK(total - 1)"],
        title="LINGER Self-Loop", arc_dx=2.6, accent="#b45309",
    )

    save_diagram(fig, out_dir, "receiver_gbn", formats)


# ---------------------------------------------------------------------------
# 5. Sender - Selective Repeat
# ---------------------------------------------------------------------------
def build_sender_sr(out_dir, formats=("pdf",)):
    fig, ax = setup_canvas(118, 49, (11.8, 4.9), "Sender FSM — Selective Repeat (Per-Packet Timers)")

    draw_init_dot(ax, 3.3, 14.8)
    draw_state(ax, 17.5, 14.8, 16.5, 6.6, "HANDSHAKE", "", "normal")
    draw_state(ax, 54.5, 14.8, 30.5, 9.0, "RUNNING", "window [base, nextseq)\none timer per packet", "normal")
    draw_state(ax, 104.0, 21.5, 14.5, 6.8, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 104.0, 7.6, 14.5, 6.8, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.3, 14.8), (8.8, 14.8))
    draw_edge(ax, (26.1, 14.8), (38.8, 14.8), "START_ACK", label_pos=(32.5, 17.9), fontsize=8.2)
    draw_edge(ax, (70.1, 16.8), (96.0, 21.1), "base == total", label_pos=(83.2, 22.0), fontsize=8.2)
    draw_edge(ax, (70.1, 12.5), (96.0, 8.4), "n timed out >\nmax_retries", label_pos=(83.0, 6.9), fontsize=8.0, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=54.5, state_top_y=19.3, box_cx=47.5, box_y0=26.6, box_w=78.0,
        items=[
            "nextseq < base + W / send DATA(nextseq), arm its timer",
            "ACK a, n = base + fwd(a, base) in window /\nmark n acked, sample RTT if never retx, slide base over acked packets",
            "ACK outside window / ignore",
            "timer(n) expires / retransmit n only; RTO *= 2 only if n == base",
        ],
        title="RUNNING Self-Loop Transitions", arc_dx=3.8,
    )

    save_diagram(fig, out_dir, "sender_sr", formats)


# ---------------------------------------------------------------------------
# 6. Receiver - Selective Repeat
# ---------------------------------------------------------------------------
def build_receiver_sr(out_dir, formats=("pdf",)):
    fig, ax = setup_canvas(118, 50, (11.8, 5.0), "Receiver FSM — Selective Repeat (Out-of-Order Buffering)")

    draw_init_dot(ax, 3.3, 16.5)
    draw_state(ax, 15.5, 16.5, 14.8, 6.6, "WAIT_START", "", "normal")
    draw_state(ax, 47.5, 16.5, 28.5, 8.0, "RECEIVING", "window [rcv_base, rcv_base + W)", "normal")
    draw_state(ax, 85.5, 16.5, 16.0, 6.8, "LINGER", "", "linger")
    draw_state(ax, 110.0, 16.5, 12.0, 6.4, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 85.5, 5.4, 14.8, 6.4, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.3, 16.5), (7.7, 16.5))
    draw_edge(ax, (23.3, 16.5), (32.8, 16.5), "START ok /\nSTART_ACK", label_pos=(28.0, 20.1), fontsize=8.0)
    draw_edge(ax, (62.2, 16.5), (77.1, 16.5), "rcv_base == total /\nwrite file", label_pos=(69.6, 20.1), fontsize=7.9)
    draw_edge(ax, (93.9, 16.5), (103.3, 16.5), "linger_ms\nsilent", label_pos=(98.6, 20.1), fontsize=7.9)
    draw_edge(ax, (55.0, 12.1), (77.5, 6.1), "idle timeout", label_pos=(65.5, 7.4), fontsize=8.1, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=47.5, state_top_y=20.5, box_cx=41.5, box_y0=27.2, box_w=73.5,
        items=[
            "off = fwd(s, rcv_base) < W (checked first) /\nbuffer if new, ACK s, deliver contiguous, slide rcv_base",
            "1 <= fwd(rcv_base, s) <= W / old: re-ACK s, drop data",
            "otherwise / ignore",
            "corrupt / drop, no ACK",
        ],
        title="RECEIVING Self-Loop Transitions", arc_dx=3.5,
    )
    draw_self_loop_box(
        ax, state_cx=85.5, state_top_y=19.9, box_cx=98.5, box_y0=29.2, box_w=27.5,
        items=["old DATA / re-ACK"],
        title="LINGER Self-Loop", arc_dx=2.6, accent="#b45309",
    )

    save_diagram(fig, out_dir, "receiver_sr", formats)


def render_all(out_dir, formats=("pdf",)):
    """Render all 6 FSM diagrams into out_dir."""
    builders = [
        build_sender_sw,
        build_receiver_sw,
        build_sender_gbn,
        build_receiver_gbn,
        build_sender_sr,
        build_receiver_sr,
    ]
    for fn in builders:
        fn(out_dir, formats=formats)


def main():
    parser = argparse.ArgumentParser(description="Render clean FSM diagrams via matplotlib")
    parser.add_argument("--out", default="report/figures/fsm", help="Output directory")
    parser.add_argument("--all-formats", action="store_true", help="Also write PNG and SVG alongside PDF")
    args = parser.parse_args()
    formats = ("png", "pdf", "svg") if args.all_formats else ("pdf",)
    render_all(args.out, formats=formats)
    print(f"Rendered 6 FSM diagrams ({', '.join(formats)}) into {args.out}")


if __name__ == "__main__":
    main()
