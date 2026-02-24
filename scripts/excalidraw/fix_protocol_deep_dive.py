#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/fix-protocol-deep-dive.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/fix_protocol_deep_dive.py

Needs the sd_diagram generator (Python + headless Chrome renderer). It is not
part of this repo; point SD_DIAGRAM_DIR at the folder that holds sd_diagram.py.
Writes name.excalidraw (editable source) and name.svg next to the post.
"""
import os
import sys

TOOL = os.environ.get("SD_DIAGRAM_DIR", os.path.expanduser(
    "~/Desktop/Projects/assesments/revolut-sys-des/tools/excalidraw"))
sys.path.insert(0, TOOL)
from sd_diagram import Diagram  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                   "content", "posts", "fix-protocol-deep-dive", "static")

XA, XB = 100, 700  # lifeline x of the left and right party
BANDS = []  # (top, bottom) of every band, so lifelines can be cut around them


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def lanes(d, left, right, y_end, w=170):
    """Two lane headers on top with vertical lifelines. Time runs downwards.

    Call it last: the lifelines are cut around the bands placed with band().
    """
    for i, (name, x) in enumerate(((left, XA), (right, XB))):
        d.box(name, x - w / 2, 0, w=w, h=60, id=f"lane{i}")
        y = 70
        for top, bottom in sorted(BANDS):
            d.arrow((x, y), (x, top - 4), head="", color="gray", width=1)
            y = bottom + 4
        if y < y_end:
            d.arrow((x, y), (x, y_end), head="", color="gray", width=1)
    BANDS.clear()


def msg(d, y, label, back=False, color=None, dashed=False):
    """Horizontal message arrow at height y with its label above the line."""
    a, b = (XA + 8, y), (XB - 8, y)
    if back:
        a, b = b, a
    d.arrow(a, b, color=color, dashed=dashed)
    lines = label.count("\n") + 1
    d.text(label, (XA + XB) / 2, y - 8 - 12.5 * lines, anchor="center", align="center", color=color)


def band(d, y, label, fill="yellow"):
    """A state note spanning both lifelines."""
    n = d.box(label, XA - 40, y, w=XB - XA + 80, h=50, fill=fill, id=f"band{y}")
    BANDS.append((n.y, n.y + n.h))  # the box may have grown to fit its text


def layers():
    d = Diagram()
    app = [d.box(t, 130 + i * 250, 0, w=220, h=70, fill="blue", id=f"a{i}")
           for i, t in enumerate(["Orders", "Executions", "Market Data"])]
    ga = d.group("Application layer: business messages", app, padding=26, color="blue")
    ses = [d.box(t, i * 250, 230, w=230, h=70, fill="orange", id=f"s{i}")
           for i, t in enumerate(["Logon / Logout", "Heartbeat", "Sequence Numbers", "Recovery"])]
    d.group("Session layer: keeps the conversation reliable", ses, padding=26, color="orange")
    tcp = d.box("Reliable byte stream", 340, 460, w=300, h=70, fill="gray", id="tcp")
    d.group("TCP/IP", [tcp], padding=26, color="gray")
    d.arrow((490, 100), (490, 172))
    d.arrow((490, 330), (490, 402))
    save(d, "fix-protocol-layers")


def lifecycle():
    d = Diagram()
    msg(d, 130, "Logon (MsgType=A)", color="blue")
    msg(d, 200, "Logon (MsgType=A)", back=True, color="blue")
    band(d, 230, "session established", fill="green")
    msg(d, 350, "NewOrderSingle (D)")
    msg(d, 420, "ExecutionReport (8)", back=True)
    msg(d, 500, "Heartbeat (0)", dashed=True, color="gray")
    msg(d, 570, "Heartbeat (0)", back=True, dashed=True, color="gray")
    msg(d, 650, "Logout (5)", color="red")
    msg(d, 720, "Logout (5)", back=True, color="red")
    band(d, 750, "session closed", fill="gray")
    lanes(d, "Initiator", "Acceptor", 800)
    save(d, "fix-session-lifecycle")


def resend(d, y, first, last):
    """Replayed messages first..last, one arrow each. Returns y after the block."""
    for n in range(first, last + 1):
        msg(d, y, f"Msg {n}  (PossDupFlag=Y)", color="green")
        y += 62
    return y


def sequence_gap():
    d = Diagram()
    msg(d, 130, "Msg SeqNum=93")
    msg(d, 195, "Msg SeqNum=94")
    # messages that never arrive: the arrow stops halfway
    d.arrow((XA + 8, 265), (430, 265), color="red", dashed=True)
    d.text("x", 440, 250, color="red")
    d.text("Msg 95 to 99", 190, 228, color="red")
    d.text("lost in a\nnetwork failure", 480, 240, color="red")
    msg(d, 345, "Msg SeqNum=100")
    d.text("expected 95, got 100:\ngap detected", XB + 30, 320, color="red")
    msg(d, 430, "Resend Request\nBeginSeqNo=95, EndSeqNo=99", back=True, color="blue")
    y = resend(d, 520, 95, 99)
    band(d, y - 30, "gap filled, normal messaging resumes", fill="green")
    lanes(d, "Client", "Broker", 850)
    save(d, "fix-sequence-gap")


def message_recovery():
    d = Diagram()
    band(d, 85, "connection lost, then reconnect", fill="red")
    msg(d, 200, "Logon (NextNumOut=150)")
    d.text("expected SeqNum=145:\ngap is 145 to 149", XB + 30, 176, color="red")
    msg(d, 270, "Logon (NextNumOut=200)", back=True)
    msg(d, 365, "Resend Request\nBeginSeqNo=145, EndSeqNo=149", back=True, color="blue")
    y = resend(d, 455, 145, 149)
    band(d, y - 30, "recovery complete, normal messaging resumes", fill="green")
    lanes(d, "Initiator", "Acceptor", 790)
    save(d, "fix-message-recovery")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    for f in (layers, lifecycle, sequence_gap, message_recovery):
        f()
