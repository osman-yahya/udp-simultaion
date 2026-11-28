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

    # Subtle drop shadow
    shadow = FancyBboxPatch(
        (x0 + 0.45, y0 - 0.45), w, h,
        boxstyle="round,pad=0.35,rounding_size=1.8",
        facecolor="#cbd5e1", edgecolor="none", alpha=0.45, zorder=1,
    )
    ax.add_patch(shadow)

    if double_border:
        outer = FancyBboxPatch(
            (x0 - 0.55, y0 - 0.55), w + 1.1, h + 1.1,
            boxstyle="round,pad=0.35,rounding_size=2.1",
            facecolor="none", edgecolor=style["edge"], linewidth=1.6, zorder=2,
        )
        ax.add_patch(outer)

    box = FancyBboxPatch(
        (x0, y0), w, h,
        boxstyle="round,pad=0.35,rounding_size=1.7",
        facecolor=style["face"], edgecolor=style["edge"], linewidth=1.8, zorder=3,
    )
    ax.add_patch(box)

    if subtitle:
        lines = subtitle.count("\n") + 1
        title_dy = 0.95 + 0.35 * lines
        sub_dy = -1.0 - 0.15 * (lines - 1)
        ax.text(
            cx, cy + title_dy, title,
            ha="center", va="center", fontsize=8.8, fontweight="bold",
            color=style["text"], zorder=4, family="sans-serif",
        )
        ax.text(
            cx, cy + sub_dy, subtitle,
            ha="center", va="center", fontsize=7.6,
            color=style["sub"], zorder=4, family="sans-serif", linespacing=1.22,
        )
    else:
        ax.text(
            cx, cy, title,
            ha="center", va="center", fontsize=8.8, fontweight="bold",
            color=style["text"], zorder=4, family="sans-serif",
        )


def draw_init_dot(ax, cx, cy, r=0.85):
    """Draw the UML-style filled start state dot."""
    dot = Circle((cx, cy), r, facecolor="#0f172a", edgecolor="#0f172a", zorder=4)
    ax.add_patch(dot)


def draw_edge(
    ax, p1, p2, label="", rad=0.0, label_pos=None,
    label_t=0.5, dy=0.0, dx=0.0, color="#334155", lw=1.35, fontsize=7.5,
):
    """Draw a directed transition arrow with an opaque pill background for its label."""
    arrow = FancyArrowPatch(
        p1, p2,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=5.5,head_width=3.2",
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
            family="sans-serif", linespacing=1.18, zorder=6,
            bbox=dict(
                boxstyle="round,pad=0.28,rounding_size=0.4",
                facecolor="white", edgecolor="#e2e8f0", linewidth=0.7, alpha=0.97,
            ),
        )


def draw_self_loop_box(
    ax, state_cx, state_top_y, box_cx, box_y0, box_w, items,
    title="Self-Loop Transitions", arc_dx=3.2, accent="#475569",
):
    """
    Draw a single clean self-loop arc leaving and returning to the top edge of a
    state, paired with a structured callout box listing all self-loop transitions.
    """
    line_h = 2.05
    header_h = 2.6
    pad_v = 1.2
    box_h = header_h + pad_v + line_h * len(items)
    x0 = box_cx - box_w / 2.0

    # Self-loop arc from top-left of state top edge curving smoothly to top-right
    p_start = (state_cx - arc_dx, state_top_y + 0.38)
    p_end = (state_cx + arc_dx, state_top_y + 0.38)
    loop_arc = FancyArrowPatch(
        p_start, p_end,
        connectionstyle="arc3,rad=-0.85",
        arrowstyle="-|>,head_length=5.2,head_width=3.0",
        color=accent, linewidth=1.4, zorder=2,
    )
    ax.add_patch(loop_arc)

    # Dashed connector from top of arc to bottom center of callout box if gap > 0.8
    arc_apex_y = state_top_y + 0.38 + arc_dx * 0.85
    if box_y0 - arc_apex_y > 0.6:
        ax.plot(
            [state_cx, box_cx], [arc_apex_y + 0.1, box_y0 - 0.15],
            linestyle=":", linewidth=1.1, color="#64748b", zorder=2,
        )

    # Callout container
    style = PALETTE["loop_box"]
    card = FancyBboxPatch(
        (x0, box_y0), box_w, box_h,
        boxstyle="round,pad=0.25,rounding_size=1.2",
        facecolor=style["face"], edgecolor=style["edge"], linewidth=1.1, zorder=5,
    )
    ax.add_patch(card)

    # Header bar
    hdr = FancyBboxPatch(
        (x0 + 0.08, box_y0 + box_h - header_h), box_w - 0.16, header_h - 0.08,
        boxstyle="round,pad=0.15,rounding_size=0.9",
        facecolor=style["header_bg"], edgecolor="none", zorder=5,
    )
    ax.add_patch(hdr)
    ax.text(
        box_cx, box_y0 + box_h - header_h / 2.0 - 0.05, title,
        ha="center", va="center", fontsize=7.6, fontweight="bold",
        color="#1e293b", zorder=6, family="sans-serif",
    )

    # Transition rows
    y_cursor = box_y0 + box_h - header_h - 1.25
    for idx, text in enumerate(items):
        bullet = f"{idx + 1}. {text}" if len(items) > 1 else text
        ax.text(
            x0 + 1.25, y_cursor, bullet,
            ha="left", va="center", fontsize=7.4, color=style["text"],
            family="sans-serif", zorder=6,
        )
        y_cursor -= line_h


def setup_canvas(width=116, height=42, figsize=(11.6, 4.2), subtitle_bar=""):
    """Create an equal-aspect matplotlib canvas."""
    fig, ax = plt.subplots(figsize=figsize, dpi=300)
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.set_aspect("equal")
    ax.axis("off")
    if subtitle_bar:
        ax.text(
            width / 2.0, height - 1.5, subtitle_bar,
            ha="center", va="center", fontsize=9.8, fontweight="bold",
            color="#0f172a", family="sans-serif",
        )
    return fig, ax


def save_diagram(fig, out_dir, name):
    """Export diagram to PNG (300 DPI), PDF, and SVG."""
    os.makedirs(out_dir, exist_ok=True)
    for ext in ("png", "pdf", "svg"):
        path = os.path.join(out_dir, f"{name}.{ext}")
        kwargs = {"bbox_inches": "tight", "pad_inches": 0.08, "facecolor": "white"}
        if ext == "png":
            kwargs["dpi"] = 300
        fig.savefig(path, **kwargs)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 1. Sender - Stop-and-Wait
# ---------------------------------------------------------------------------
def build_sender_sw(out_dir):
    fig, ax = setup_canvas(116, 44, (11.6, 4.4), "Sender FSM — Stop-and-Wait (W = 1)")

    # Horizontal spine at y = 20
    draw_init_dot(ax, 3.5, 20.0)
    draw_state(ax, 19.5, 20.0, 17.5, 7.2, "HANDSHAKE", "START sent, timer", "normal")
    draw_state(ax, 45.5, 20.0, 16.5, 7.2, "READY", "send DATA(base)", "normal")
    draw_state(ax, 76.5, 20.0, 20.0, 7.2, "WAIT_ACK(base)", "timer = send + RTO", "normal")
    draw_state(ax, 106.0, 26.5, 13.5, 6.2, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 106.0, 9.5, 13.5, 6.2, "FAIL", "exit 2", "fail", double_border=True)

    # Edges
    draw_edge(ax, (4.4, 20.0), (10.4, 20.0), "send\nSTART", label_pos=(7.3, 23.0), fontsize=7.1)
    draw_edge(ax, (28.6, 20.0), (36.9, 20.0), "START_ACK /\nRTO = rto_init", label_pos=(32.8, 24.1), fontsize=7.2)
    draw_edge(ax, (54.1, 21.4), (66.1, 21.4), "send DATA(base)", label_pos=(60.1, 24.4), fontsize=7.3)
    draw_edge(
        ax, (66.1, 18.2), (54.1, 18.2),
        "ACK(base mod 2^k) /\nKarn sample, base++",
        rad=-0.22, label_pos=(60.1, 12.2), fontsize=7.2,
    )
    draw_edge(ax, (86.8, 22.0), (98.7, 25.8), "ACK of last\npacket", label_pos=(92.7, 26.8), fontsize=7.2)
    draw_edge(ax, (86.8, 18.0), (98.7, 10.6), "> max_retries", label_pos=(92.7, 13.2), fontsize=7.2, color="#991b1b")
    draw_edge(
        ax, (19.5, 16.0), (98.7, 8.2),
        "> max_retries", rad=0.14, label_pos=(56.5, 5.2), fontsize=7.2, color="#991b1b",
    )

    # Self-loops
    draw_self_loop_box(
        ax, state_cx=19.5, state_top_y=23.6, box_cx=19.5, box_y0=29.5, box_w=27.5,
        items=["timeout / RTO *= 2, resend START"],
        title="HANDSHAKE Self-Loop", arc_dx=2.6,
    )
    draw_self_loop_box(
        ax, state_cx=76.5, state_top_y=23.6, box_cx=75.0, box_y0=29.5, box_w=38.0,
        items=[
            "corrupt or old ACK / ignore",
            "timeout / RTO *= 2, retransmit (RETX)",
        ],
        title="WAIT_ACK Self-Loop Transitions", arc_dx=3.0,
    )

    save_diagram(fig, out_dir, "sender_sw")


# ---------------------------------------------------------------------------
# 2. Receiver - Stop-and-Wait
# ---------------------------------------------------------------------------
def build_receiver_sw(out_dir):
    fig, ax = setup_canvas(116, 46, (11.6, 4.6), "Receiver FSM — Stop-and-Wait (W = 1)")

    draw_init_dot(ax, 3.2, 21.0)
    draw_state(ax, 15.0, 21.0, 14.0, 6.2, "WAIT_START", "", "normal")
    draw_state(ax, 15.0, 6.0, 22.0, 6.2, "CONFIG_MISMATCH", "exit 1", "fail", double_border=True)
    draw_state(ax, 49.0, 21.0, 22.0, 6.8, "WAIT_DATA(rcv_base)", "", "normal")
    draw_state(ax, 84.5, 21.0, 21.0, 7.2, "LINGER", "re-ACK, answer START", "linger")
    draw_state(ax, 108.5, 21.0, 11.5, 6.0, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 84.5, 6.0, 14.5, 6.0, "FAIL", "exit 2", "fail", double_border=True)

    # Edges
    draw_edge(ax, (4.1, 21.0), (7.6, 21.0))
    draw_edge(ax, (22.4, 21.0), (37.6, 21.0), "START ok /\nSTART_ACK", label_pos=(30.0, 24.4), fontsize=7.2)
    draw_edge(ax, (15.0, 17.5), (15.0, 9.7), "START, params differ", label_pos=(25.5, 13.6), fontsize=7.2, color="#991b1b")
    draw_edge(ax, (60.4, 21.0), (73.6, 21.0), "rcv_base == total /\nwrite file", label_pos=(67.0, 24.8), fontsize=7.2)
    draw_edge(ax, (95.4, 21.0), (102.2, 21.0), "linger_ms\nsilent", label_pos=(98.8, 24.4), fontsize=7.1)
    draw_edge(ax, (54.0, 17.2), (76.7, 6.9), "idle timeout", label_pos=(65.0, 10.6), fontsize=7.3, color="#991b1b")

    # Self-loops
    draw_self_loop_box(
        ax, state_cx=49.0, state_top_y=24.4, box_cx=39.5, box_y0=29.2, box_w=54.5,
        items=[
            "DATA(rcv_base mod 2^k) / store, deliver, ACK, rcv_base++",
            "DATA(rcv_base - 1) / re-ACK (duplicate)",
            "corrupt / drop, no ACK",
            "START / START_ACK",
        ],
        title="WAIT_DATA Self-Loop Transitions", arc_dx=3.2,
    )
    draw_self_loop_box(
        ax, state_cx=84.5, state_top_y=24.6, box_cx=90.5, box_y0=31.5, box_w=27.0,
        items=["any packet / re-ACK"],
        title="LINGER Self-Loop", arc_dx=2.6, accent="#b45309",
    )

    save_diagram(fig, out_dir, "receiver_sw")


# ---------------------------------------------------------------------------
# 3. Sender - Go-Back-N
# ---------------------------------------------------------------------------
def build_sender_gbn(out_dir):
    fig, ax = setup_canvas(116, 44, (11.6, 4.4), "Sender FSM — Go-Back-N (Cumulative ACK, Single Base Timer)")

    draw_init_dot(ax, 3.2, 14.5)
    draw_state(ax, 17.0, 14.5, 16.0, 6.2, "HANDSHAKE", "", "normal")
    draw_state(ax, 54.0, 14.5, 29.5, 8.6, "RUNNING", "window [base, nextseq)\none timer for base", "normal")
    draw_state(ax, 102.0, 21.0, 14.0, 6.4, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 102.0, 7.5, 14.0, 6.4, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.1, 14.5), (8.6, 14.5))
    draw_edge(ax, (25.4, 14.5), (38.9, 14.5), "START_ACK", label_pos=(32.1, 17.2), fontsize=7.5)
    draw_edge(ax, (69.1, 16.5), (94.5, 20.6), "base == total", label_pos=(82.0, 21.4), fontsize=7.5)
    draw_edge(ax, (69.1, 12.2), (94.5, 8.2), "> max_retries\nconsecutive timeouts", label_pos=(82.0, 7.0), fontsize=7.3, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=54.0, state_top_y=18.8, box_cx=52.0, box_y0=26.2, box_w=79.0,
        items=[
            "nextseq < base + W / send DATA(nextseq), nextseq++ (start timer if stopped)",
            "ACK a, off = fwd(a, base) < nextseq - base / base += off + 1, sample if never retx, restart or stop timer",
            "ACK outside window / ignore",
            "timeout / RTO *= 2, resend all [base, nextseq)",
        ],
        title="RUNNING Self-Loop Transitions", arc_dx=3.8,
    )

    save_diagram(fig, out_dir, "sender_gbn")


# ---------------------------------------------------------------------------
# 4. Receiver - Go-Back-N
# ---------------------------------------------------------------------------
def build_receiver_gbn(out_dir):
    fig, ax = setup_canvas(116, 42, (11.6, 4.2), "Receiver FSM — Go-Back-N (In-Order Accept Only)")

    draw_init_dot(ax, 3.2, 16.0)
    draw_state(ax, 15.0, 16.0, 14.0, 6.2, "WAIT_START", "", "normal")
    draw_state(ax, 46.5, 16.0, 22.0, 6.8, "WAIT_DATA(expected)", "", "normal")
    draw_state(ax, 84.5, 16.0, 15.5, 6.4, "LINGER", "", "linger")
    draw_state(ax, 108.0, 16.0, 11.5, 6.0, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 84.5, 5.2, 14.0, 6.0, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.1, 16.0), (7.6, 16.0))
    draw_edge(ax, (22.4, 16.0), (35.1, 16.0), "START ok /\nSTART_ACK", label_pos=(28.7, 19.3), fontsize=7.3)
    draw_edge(ax, (57.9, 16.0), (76.4, 16.0), "expected == total /\nwrite file", label_pos=(67.1, 19.3), fontsize=7.3)
    draw_edge(ax, (92.6, 16.0), (101.7, 16.0), "linger_ms\nsilent", label_pos=(97.1, 19.3), fontsize=7.1)
    draw_edge(ax, (52.5, 12.2), (77.0, 5.8), "idle timeout", label_pos=(64.0, 7.2), fontsize=7.3, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=46.5, state_top_y=19.4, box_cx=39.5, box_y0=25.6, box_w=63.0,
        items=[
            "s == expected mod 2^k / deliver, expected++, ACK(expected - 1)",
            "any other DATA / discard, ACK(expected - 1) if expected > 0",
            "corrupt / drop, no ACK",
        ],
        title="WAIT_DATA Self-Loop Transitions", arc_dx=3.3,
    )
    draw_self_loop_box(
        ax, state_cx=84.5, state_top_y=19.2, box_cx=94.0, box_y0=27.2, box_w=26.0,
        items=["DATA / ACK(total - 1)"],
        title="LINGER Self-Loop", arc_dx=2.5, accent="#b45309",
    )

    save_diagram(fig, out_dir, "receiver_gbn")


# ---------------------------------------------------------------------------
# 5. Sender - Selective Repeat
# ---------------------------------------------------------------------------
def build_sender_sr(out_dir):
    fig, ax = setup_canvas(116, 44, (11.6, 4.4), "Sender FSM — Selective Repeat (Per-Packet Timers)")

    draw_init_dot(ax, 3.2, 14.5)
    draw_state(ax, 17.0, 14.5, 16.0, 6.2, "HANDSHAKE", "", "normal")
    draw_state(ax, 54.0, 14.5, 29.5, 8.6, "RUNNING", "window [base, nextseq)\none timer per packet", "normal")
    draw_state(ax, 102.0, 21.0, 14.0, 6.4, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 102.0, 7.5, 14.0, 6.4, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.1, 14.5), (8.6, 14.5))
    draw_edge(ax, (25.4, 14.5), (38.9, 14.5), "START_ACK", label_pos=(32.1, 17.2), fontsize=7.5)
    draw_edge(ax, (69.1, 16.5), (94.5, 20.6), "base == total", label_pos=(82.0, 21.4), fontsize=7.5)
    draw_edge(ax, (69.1, 12.2), (94.5, 8.2), "n timed out >\nmax_retries", label_pos=(82.0, 7.0), fontsize=7.3, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=54.0, state_top_y=18.8, box_cx=50.5, box_y0=26.2, box_w=83.0,
        items=[
            "nextseq < base + W / send DATA(nextseq), arm its timer",
            "ACK a, n = base + fwd(a, base) in window / mark n acked, sample if never retx, slide base over acked packets",
            "ACK outside window / ignore",
            "timer(n) expires / retransmit n only; RTO *= 2 only if n == base",
        ],
        title="RUNNING Self-Loop Transitions", arc_dx=3.8,
    )

    save_diagram(fig, out_dir, "sender_sr")


# ---------------------------------------------------------------------------
# 6. Receiver - Selective Repeat
# ---------------------------------------------------------------------------
def build_receiver_sr(out_dir):
    fig, ax = setup_canvas(116, 44, (11.6, 4.4), "Receiver FSM — Selective Repeat (Out-of-Order Buffering)")

    draw_init_dot(ax, 3.2, 16.0)
    draw_state(ax, 15.0, 16.0, 14.0, 6.2, "WAIT_START", "", "normal")
    draw_state(ax, 46.5, 16.0, 27.5, 7.6, "RECEIVING", "window [rcv_base, rcv_base + W)", "normal")
    draw_state(ax, 84.5, 16.0, 15.5, 6.4, "LINGER", "", "linger")
    draw_state(ax, 108.0, 16.0, 11.5, 6.0, "DONE", "exit 0", "done", double_border=True)
    draw_state(ax, 84.5, 5.2, 14.0, 6.0, "FAIL", "exit 2", "fail", double_border=True)

    draw_edge(ax, (4.1, 16.0), (7.6, 16.0))
    draw_edge(ax, (22.4, 16.0), (32.4, 16.0), "START ok /\nSTART_ACK", label_pos=(27.4, 19.3), fontsize=7.2)
    draw_edge(ax, (60.6, 16.0), (76.4, 16.0), "rcv_base == total /\nwrite file", label_pos=(68.5, 19.3), fontsize=7.2)
    draw_edge(ax, (92.6, 16.0), (101.7, 16.0), "linger_ms\nsilent", label_pos=(97.1, 19.3), fontsize=7.1)
    draw_edge(ax, (54.0, 11.8), (77.0, 5.8), "idle timeout", label_pos=(64.5, 7.1), fontsize=7.3, color="#991b1b")

    draw_self_loop_box(
        ax, state_cx=46.5, state_top_y=19.8, box_cx=41.0, box_y0=26.2, box_w=75.0,
        items=[
            "off = fwd(s, rcv_base) < W (checked first) / buffer if new, ACK s, deliver contiguous, slide rcv_base",
            "1 <= fwd(rcv_base, s) <= W / old: re-ACK s, drop data",
            "otherwise / ignore",
            "corrupt / drop, no ACK",
        ],
        title="RECEIVING Self-Loop Transitions", arc_dx=3.5,
    )
    draw_self_loop_box(
        ax, state_cx=84.5, state_top_y=19.2, box_cx=97.0, box_y0=27.2, box_w=24.0,
        items=["old DATA / re-ACK"],
        title="LINGER Self-Loop", arc_dx=2.5, accent="#b45309",
    )

    save_diagram(fig, out_dir, "receiver_sr")


def render_all(out_dir):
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
        fn(out_dir)


def main():
    parser = argparse.ArgumentParser(description="Render clean FSM diagrams via matplotlib")
    parser.add_argument("--out", default="report/figures/fsm", help="Output directory")
    args = parser.parse_args()
    render_all(args.out)
    print(f"Rendered 6 FSM diagrams (PNG, PDF, SVG) into {args.out}")


if __name__ == "__main__":
    main()
