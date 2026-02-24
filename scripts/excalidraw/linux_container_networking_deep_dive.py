#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/linux-container-networking-deep-dive.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/linux_container_networking_deep_dive.py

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
                   "content", "posts", "linux-container-networking-deep-dive", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def netfilter_packet_flow():
    d = Diagram()
    W, H = 200, 64

    def hook(name, x, y):
        return d.box(name, x, y, w=W, h=H, fill="blue")

    pre = hook("PREROUTING", 300, 80)
    route = d.box("routing\ndecision", 310, 230, w=180, h=84, fill="yellow", dashed=True)
    inp = hook("INPUT", 0, 400)
    fwd = hook("FORWARD", 600, 400)
    proc = d.service("local process", 0, 550, w=W, h=80)
    outp = hook("OUTPUT", 0, 720)
    post = hook("POSTROUTING", 600, 720)

    d.text("packet arrives", 330, 0)
    d.arrow((400, 32), pre)
    d.arrow(pre, route)
    d.arrow(route, inp, "for this host", from_side="left", to_side="top",
            via=[(100, 272)], label_at=(120, 232))
    d.arrow(route, fwd, "passing through", from_side="right", to_side="top",
            via=[(700, 272)], label_at=(520, 232))
    d.arrow(inp, proc)
    d.arrow(proc, outp, "locally generated\npacket", label_at=(135, 645))
    d.arrow(outp, post)
    d.arrow(fwd, post)
    d.arrow(post, (700, 860))
    d.text("packet leaves", 635, 870)
    d.text("DNAT", 520, 98)
    d.text("SNAT", 820, 738)
    save(d, "netfilter-packet-flow")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    netfilter_packet_flow()
