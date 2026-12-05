#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/atomics-go-cpp-deep-dive.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/atomics_go_cpp_deep_dive.py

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
                   "content", "posts", "atomics-go-cpp-deep-dive", "static")

C0, CL, C1 = 130, 520, 910  # lifeline x of Core 0, the cache line, Core 1
BOXES = []  # (lifeline x, top, bottom) of boxes sitting on a lifeline


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def lanes(d, y_end, w=180):
    """Three lane headers on top with vertical lifelines. Time runs downwards.

    Call it last: the lifelines are cut around the boxes placed with on().
    """
    for i, (name, x) in enumerate((("Core 0", C0), ("Cache line\n(counter)", CL), ("Core 1", C1))):
        d.box(name, x - w / 2, 0, w=w, h=80, id=f"lane{i}")
        y = 90
        for top, bottom in sorted((t, b) for bx, t, b in BOXES if bx == x):
            d.arrow((x, y), (x, top - 4), head="", color="gray", width=1)
            y = bottom + 4
        if y < y_end:
            d.arrow((x, y), (x, y_end), head="", color="gray", width=1)
    BOXES.clear()


def msg(d, xa, xb, y, label, color=None, dashed=False):
    """Horizontal arrow from lifeline xa to lifeline xb with its label above the line."""
    s = 8 if xb > xa else -8
    d.arrow((xa + s, y), (xb - s, y), color=color, dashed=dashed)
    lines = label.count("\n") + 1
    d.text(label, (xa + xb) / 2, y - 8 - 12.5 * lines, anchor="center", align="center", color=color)


def on(d, x, y, label, fill=None, w=170, h=50):
    """A box sitting on the lifeline at x: local work or the state of the line."""
    n = d.box(label, x - w / 2, y, w=w, h=h, fill=fill, id=f"on{x}_{y}")
    BOXES.append((x, n.y, n.y + n.h))  # the box may have grown to fit its text
    return n


def x86_lock():
    d = Diagram()
    d.text("MOV EAX, 1\nLOCK XADD [counter], EAX", CL, -60, anchor="center", align="center")
    msg(d, C0, CL, 150, "request exclusive\nownership", color="blue")
    msg(d, CL, C1, 230, "invalidate your copy", color="blue")
    msg(d, C1, CL, 300, "acknowledged", color="blue", dashed=True)
    on(d, CL, 330, "Modified:\nCore 0 owns the line", fill="yellow", w=250, h=70)
    on(d, C0, 420, "read 42\nadd 1\nwrite 43", fill="green", h=100)
    msg(d, C1, CL, 490, "Core 1 wants the line:\nrequest is queued", color="red", dashed=True)
    on(d, CL, 560, "released", w=150)
    msg(d, CL, C1, 680, "Core 1 gets\nexclusive ownership", color="blue")
    on(d, C1, 710, "read 43\nadd 1\nwrite 44", fill="green", h=100)
    on(d, CL, 835, "counter = 44", fill="yellow")
    lanes(d, 885)
    save(d, "x86-lock-atomic")


def arm_ll_sc():
    d = Diagram()
    on(d, CL, 120, "counter = 42", fill="yellow")
    msg(d, C0, CL, 230, "LDXR: read 42,\nset monitor", color="blue")
    msg(d, C1, CL, 310, "LDXR: read 42,\nset monitor", color="blue")
    on(d, C0, 340, "ADD 1 = 43")
    on(d, C1, 340, "ADD 1 = 43")
    msg(d, C1, CL, 460, "STXR 43: success", color="green")
    on(d, CL, 485, "counter = 43", fill="yellow")
    msg(d, CL, C0, 610, "Core 1's store clears\nCore 0's monitor", color="red", dashed=True)
    msg(d, C0, CL, 690, "STXR 43: fails", color="red")
    on(d, C0, 720, "retry", fill="red", w=110)
    msg(d, C0, CL, 850, "LDXR: read 43,\nset monitor", color="blue")
    on(d, C0, 880, "ADD 1 = 44")
    msg(d, C0, CL, 1000, "STXR 44: success", color="green")
    on(d, CL, 1030, "counter = 44", fill="yellow")
    lanes(d, 1080)
    save(d, "arm-ll-sc-atomic")


def lost_update():
    d = Diagram()
    steps = ("READ(0)", "ADD(1)", "WRITE(1)")
    w, gap, shift = 130, 60, 95
    for g, (name, y) in enumerate((("Goroutine 1", 0), ("Goroutine 2", 110))):
        d.text(name, 0, y + 20)
        x0 = 170 + g * shift
        prev = None
        for k, step in enumerate(steps):
            n = d.box(step, x0 + k * (w + gap), y, w=w, h=64,
                      fill={0: "yellow", 2: "red"}.get(k), id=f"g{g}s{k}")
            if prev:
                d.arrow(prev, n)
            prev = n
    d.arrow((170, 225), (930, 225), "time", color="gray", label_at=(860, 235))
    d.text("Expected: 2", 170, 285)
    d.text("Actual: 1, one update is lost", 170, 325, color="red")
    save(d, "lost-update")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    for f in (x86_lock, arm_ll_sc, lost_update):
        f()
