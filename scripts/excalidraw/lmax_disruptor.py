#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/lmax-disruptor.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/lmax_disruptor.py

Needs the sd_diagram generator (Python + headless Chrome renderer). It is not
part of this repo; point SD_DIAGRAM_DIR at the folder that holds sd_diagram.py.
Writes name.excalidraw (editable source) and name.svg next to the post.
"""
import math
import os
import sys

TOOL = os.environ.get("SD_DIAGRAM_DIR", os.path.expanduser(
    "~/Desktop/Projects/assesments/revolut-sys-des/tools/excalidraw"))
sys.path.insert(0, TOOL)
from sd_diagram import Diagram  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                   "content", "posts", "lmax-disruptor", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def ring_buffer():
    d = Diagram()
    cx, cy, R = 500, 300, 210

    def at(deg, r=R):
        a = math.radians(deg - 90)
        return cx + r * math.cos(a), cy + r * math.sin(a)

    slots = {}
    for i in range(8):
        x, y = at(i * 45)
        fill = {2: "green", 5: "yellow"}.get(i)
        slots[i] = d.box(str(i), x - 36, y - 30, w=72, h=60, fill=fill, id=f"s{i}")
    for i in range(8):
        d.arrow(slots[i], slots[(i + 1) % 8], head="")
    cons = d.service("Consumer", 840, 255, w=160, h=90, fill="green")
    prod = d.service("Producer", 0, 400, w=160, h=90, fill="yellow")
    d.arrow(cons, slots[2], "reads slot 2", color="green", label_at=(790, 205))
    d.arrow(prod, slots[5], "writes slot 5", color="orange", label_at=(120, 365))
    d.text("8 slots,\nallocated once", cx - 72, cy - 28)
    d.text("after slot 7 both wrap around to slot 0", 310, 580)
    save(d, "ring-buffer")


def false_sharing():
    d = Diagram()
    ta = d.service("Thread A\non core 1", 20, 0, w=200, h=90, fill="red")
    tb = d.service("Thread B\non core 2", 700, 0, w=200, h=90, fill="blue")
    a_cur = d.box("producer cursor", 0, 220, w=240, h=70, fill="red", id="a_cur")
    a_seq = d.box("consumer sequence", 0, 310, w=240, h=70, id="a_seq")
    b_cur = d.box("producer cursor", 680, 220, w=240, h=70, id="b_cur")
    b_seq = d.box("consumer sequence", 680, 310, w=240, h=70, fill="blue", id="b_seq")
    d.group(None, [a_cur, a_seq], padding=22)
    d.group(None, [b_cur, b_seq], padding=22)
    d.text("core 1's copy of the line", 5, 415)
    d.text("core 2's copy of the line", 685, 415)
    d.arrow(ta, a_cur, "writes", color="red", from_side="bottom", to_side="top", label_at=(135, 115))
    d.arrow(tb, b_seq, "writes", color="blue", from_side="right", to_side="right",
            via=[(975, 45), (975, 345)], label_at=(990, 180))
    d.arrow((275, 255), (645, 255), "core 2's copy goes stale", color="red", label_at=(345, 215))
    d.arrow((645, 345), (275, 345), "core 1's copy goes stale", color="blue", label_at=(345, 360))
    d.text("Both variables sit on one 64-byte cache line,\n"
           "so every write invalidates the whole line on the other core.", 150, 490)
    save(d, "false-sharing")


def multicast():
    d = Diagram()
    p = d.service("Producer", 0, 170, w=150, h=90, fill="yellow")
    rb = d.service("Ring\nbuffer", 270, 155, w=150, h=120, fill="green")
    c1 = d.service("C1\nown sequence", 560, 0, w=190, h=90)
    c2 = d.service("C2\nown sequence", 560, 340, w=190, h=90)
    c3 = d.service("C3\nown sequence", 860, 170, w=190, h=90, fill="blue")
    d.arrow(p, rb, "writes", label_at=(180, 175))
    d.arrow(rb, c1, "reads", label_at=(440, 75))
    d.arrow(rb, c2, "reads", label_at=(440, 330))
    d.arrow(rb, c3, "reads", label_at=(610, 180))
    d.arrow(c1, c3, dashed=True, color="red")
    d.arrow(c2, c3, dashed=True, color="red")
    d.text("C3's sequence barrier\nwatches C1 and C2", 850, 20, color="red")
    d.text("C1 and C2 read every event independently.\n"
           "C3 takes a slot only after both C1 and C2 have passed it.", 240, 480)
    save(d, "multicast")


def lmax_architecture():
    d = Diagram()
    net_in = d.box("Network in", 215, 0, w=190, h=60, fill="gray")
    stages = [d.box(t, i * 210, 170, w=190, h=80, fill="green", id=f"in{i}")
              for i, t in enumerate(["Unmarshal", "Journal\nto disk", "Replicate\nto backups"])]
    d.group("Input Disruptor: three consumers in parallel", stages, padding=26)
    blp = d.service("Business Logic Processor\none thread, all state in memory", 110, 400, w=400, h=100, fill="yellow")
    out = d.box("Output Disruptor", 190, 610, w=240, h=70, fill="blue")
    net_out = d.box("Network out", 215, 770, w=190, h=60, fill="gray")
    d.arrow(net_in, (310, 108))
    d.arrow((310, 280), blp, "after all three finish", to_side="top", label_at=(330, 320))
    d.arrow(blp, out)
    d.arrow(out, net_out)
    save(d, "lmax-architecture")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    for f in (ring_buffer, false_sharing, multicast, lmax_architecture):
        f()
